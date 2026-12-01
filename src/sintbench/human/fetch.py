"""Polite, cached page fetching, directly or through a Wayback Machine snapshot.

Every page is fetched at most once: the body and the final URL are cached on disk, so re-running the scraper after a
parser or filter change needs no network. Live requests honour robots.txt and wait `DELAY_SECONDS` per host.

A Wayback request for timestamp T redirects to the capture closest to T, which can be newer than asked. The capture
timestamp is read from the final URL, so callers can reject captures from after the human-only cutoff.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import urllib.robotparser
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from sintbench.paths import SCRAPE_CACHE_DIR

log = logging.getLogger(__name__)

USER_AGENT = "sintbench-research/0.1 (non-commercial benchmark; contact via repository)"
DELAY_SECONDS = 1.5
HOST_DELAY_SECONDS = {"web.archive.org": 5.0}
"""The Wayback Machine refuses connections for a while when hit faster than about 15 requests a minute."""
RETRIES = 4
BACKOFF_SECONDS = 30.0
"""Wait before the first retry; doubles each time."""
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
TIMEOUT_SECONDS = 60
WAYBACK = "https://web.archive.org/web/"
WAYBACK_URL = re.compile(r"^https?://web\.archive\.org/web/(\d{4,14})[a-z_]*/(.+)$")

_last_request: dict[str, float] = {}
_lock = threading.Lock()


class FetchError(RuntimeError):
    """The page could not be had: not cached offline, disallowed by robots.txt, or HTTP failure after retries."""


@dataclass(frozen=True)
class Page:
    """A fetched page, from the network or the cache."""

    url: str
    """The URL as listed in the source manifest (the original, not the Wayback URL)."""
    final_url: str
    html: str
    captured: date | None
    """Wayback capture date; None for a live fetch."""
    cached: bool = False


def wayback_url(url: str, timestamp: str) -> str:
    """Raw snapshot URL (`id_` drops the Wayback toolbar and keeps the page's own markup)."""
    return f"{WAYBACK}{timestamp}id_/{url}"


def capture_date(final_url: str) -> date | None:
    """Capture date from a Wayback URL; None for a non-Wayback URL. Missing month or day count as 1."""
    match = WAYBACK_URL.match(final_url)
    if not match:
        return None
    ts = match.group(1).ljust(8, "0")
    return date(int(ts[:4]), max(1, int(ts[4:6])), max(1, int(ts[6:8])))


META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.IGNORECASE)


def decode(content: bytes, header_charset: str | None) -> str:
    """Decode a page: charset from the HTTP header, else from a <meta> tag, else UTF-8 with a Windows-1252 fallback.

    Many old Dutch pages are Latin-1/Windows-1252 and Wayback doesn't always pass the original header on.
    """
    declared = header_charset
    if not declared and (match := META_CHARSET.search(content[:4096])):
        declared = match.group(1).decode("ascii")
    for encoding in filter(None, (declared, "utf-8")):
        try:
            return content.decode(_windows(encoding))
        except (LookupError, UnicodeDecodeError):
            continue
    return content.decode("cp1252", errors="replace")


def _windows(encoding: str) -> str:
    """Browsers read a declared ISO-8859-1 as Windows-1252 (curly quotes, euro sign); so do we."""
    return "cp1252" if encoding.lower().replace("_", "-") in ("iso-8859-1", "latin-1", "latin1") else encoding


def _cache_path(request_url: str, cache_dir: Path) -> Path:
    return cache_dir / f"{hashlib.sha256(request_url.encode()).hexdigest()[:32]}.json"


@cache
def _robots(origin: str) -> urllib.robotparser.RobotFileParser:
    parser = urllib.robotparser.RobotFileParser()
    try:
        response = httpx.get(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
        parser.parse(response.text.splitlines() if response.status_code == 200 else [])
    except httpx.HTTPError as error:
        log.warning("robots.txt for %s unreadable (%s); treating as allowed", origin, error)
        parser.parse([])
    return parser


def allowed(url: str) -> bool:
    """Whether robots.txt of the live site allows `url`. Wayback snapshots are served by the archive, not the site."""
    if WAYBACK_URL.match(url):
        return True
    parts = urlsplit(url)
    return _robots(f"{parts.scheme}://{parts.netloc}").can_fetch(USER_AGENT, url)


def _wait_turn(host: str) -> None:
    with _lock:
        wait = _last_request.get(host, 0.0) + HOST_DELAY_SECONDS.get(host, DELAY_SECONDS) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.monotonic()


def _get_with_retries(request_url: str) -> httpx.Response:
    """GET with a per-host pace; connection errors, timeouts, 429 and 5xx are retried with exponential backoff."""
    host = urlsplit(request_url).netloc
    for attempt in range(RETRIES + 1):
        _wait_turn(host)
        log.info("fetching %s", request_url)
        try:
            response = httpx.get(
                request_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS, follow_redirects=True
            )
        except httpx.TransportError as error:
            problem = str(error) or type(error).__name__
        else:
            if response.status_code == 200:
                return response
            if response.status_code not in RETRY_STATUS:
                raise FetchError(f"{request_url}: HTTP {response.status_code}")
            problem = f"HTTP {response.status_code}"
        if attempt < RETRIES:
            pause = BACKOFF_SECONDS * 2**attempt
            log.warning("%s: %s; retrying in %.0fs", request_url, problem, pause)
            time.sleep(pause)
    raise FetchError(f"{request_url}: {problem} after {RETRIES} retries")


def fetch(url: str, *, snapshot: str | None = None, cache_dir: Path = SCRAPE_CACHE_DIR, offline: bool = False) -> Page:
    """Fetch `url`, through the Wayback capture closest to `snapshot` (YYYYMMDD[hhmmss]) when given.

    Args:
        offline: only use the cache; raise FetchError for a page that isn't cached.
    """
    request_url = wayback_url(url, snapshot) if snapshot else url
    path = _cache_path(request_url, cache_dir)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return Page(
            url=url,
            final_url=data["final_url"],
            html=data["html"],
            captured=capture_date(data["final_url"]),
            cached=True,
        )
    if offline:
        raise FetchError(f"{url}: not cached and running offline")
    if not allowed(request_url):
        raise FetchError(f"{url}: disallowed by robots.txt")

    response = _get_with_retries(request_url)

    final_url = str(response.url)
    path.parent.mkdir(parents=True, exist_ok=True)
    html = decode(response.content, response.charset_encoding)
    path.write_text(json.dumps({"final_url": final_url, "html": html}, ensure_ascii=False), encoding="utf-8")
    return Page(url=url, final_url=final_url, html=html, captured=capture_date(final_url))
