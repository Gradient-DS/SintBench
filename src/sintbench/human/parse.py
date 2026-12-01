"""The source manifest and turning a fetched page into poem candidates.

Each source in `benchmark/human_sources.yaml` lists its pages and says where the poems are (a CSS selector) and how
one match divides into poems (`split`):

- `element`: every match is one poem;
- `headings`: a match is a container; a heading (h1–h6) starts a new poem and becomes its title;
- `separator`: a match holds several poems, divided by lines matching the source's `separator` regex.

For pages without usable markup, `pattern` (a regex on the raw HTML, group 1 is the poem) replaces the selector.
`exclude` lists CSS selectors removed first, such as quoted posts and signatures on a forum. `trim` cuts
non-rhyming text around a poem (see `clean.trim_chat`).
A page may be given as a Wayback URL (`https://web.archive.org/web/<timestamp>id_/<url>`): it is split into its
original URL and snapshot.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import PreformattedString

from sintbench.human.fetch import WAYBACK_URL
from sintbench.paths import HUMAN_SOURCES_PATH

SPLITS = ("element", "headings", "separator")
KINDS = ("contest", "forum", "site", "news", "edu", "book")
BLOCK_TAGS = frozenset({"p", "div", "li", "blockquote", "pre", "tr", "section", "article", "dd", "dt", "table"})
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


class ManifestError(ValueError):
    """The source manifest is malformed or inconsistent."""


@dataclass(frozen=True)
class PageSpec:
    """One page of a source as listed in the manifest, with any Wayback URL split into URL and snapshot."""

    url: str
    snapshot: str | None = None
    """Wayback timestamp (YYYYMMDD…) to fetch the page from; None fetches the live page."""
    date: date | None = None
    """Known publication date of the page; None means only the capture date is known."""


@dataclass(frozen=True)
class Source:
    """One website in the manifest and how to find poems on its pages."""

    id: str
    kind: str
    pages: tuple[PageSpec, ...]
    selector: str | None = None
    pattern: str | None = None
    """Regex on the raw HTML (dot matches newlines); group 1 of each match is one poem. Used instead of `selector`."""
    exclude: tuple[str, ...] = ()
    split: str = "element"
    separator: str | None = None
    trim: bool = False
    """Cut non-rhyming text around each poem (forum chat, "Naam:"/"Titel:" lines above a contest entry)."""
    notes: str = ""


@dataclass(frozen=True)
class Manifest:
    """The parsed `human_sources.yaml`."""

    cutoff: date
    """Poems must be dated before this day to count as human-written (ChatGPT launched 2022-11-30)."""
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class Candidate:
    """A piece of text that might be a poem, before any filtering."""

    source_id: str
    url: str
    text: str
    title: str | None = None
    page_title: str | None = None
    date: date | None = None
    """Earliest evidence of existence: the known publication date, else the Wayback capture date."""
    extra: dict = field(default_factory=dict)


def _as_date(value) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _page(raw, defaults: dict) -> PageSpec:
    if isinstance(raw, str):
        raw = {"url": raw}
    url = raw["url"]
    snapshot = raw.get("snapshot", defaults.get("snapshot"))
    if wayback := WAYBACK_URL.match(url):
        snapshot, url = wayback.group(1), wayback.group(2)
    return PageSpec(
        url=url,
        snapshot=str(snapshot) if snapshot is not None else None,
        date=_as_date(raw.get("date", defaults.get("date"))),
    )


def load_manifest(path: Path = HUMAN_SOURCES_PATH) -> Manifest:
    """Parse and validate the manifest; raises ManifestError naming the offending source."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources, seen = [], set()
    for item in raw.get("sources") or []:
        sid = item.get("id", "?")
        try:
            source = Source(
                id=item["id"],
                kind=item["kind"],
                pages=tuple(_page(p, item) for p in item["pages"]),
                selector=item.get("selector"),
                pattern=item.get("pattern"),
                exclude=tuple(item.get("exclude") or ()),
                split=item.get("split", "element"),
                separator=item.get("separator"),
                trim=bool(item.get("trim", False)),
                notes=item.get("notes", ""),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ManifestError(f"{sid}: malformed source: {error!r}") from error
        if source.id in seen:
            raise ManifestError(f"{sid}: duplicate id")
        if (source.selector is None) == (source.pattern is None):
            raise ManifestError(f"{sid}: give either a selector or a pattern")
        if source.kind not in KINDS:
            raise ManifestError(f"{sid}: kind must be one of {KINDS}")
        if source.split not in SPLITS:
            raise ManifestError(f"{sid}: split must be one of {SPLITS}")
        if source.split == "separator" and not source.separator:
            raise ManifestError(f"{sid}: split 'separator' needs a separator regex")
        seen.add(source.id)
        sources.append(source)
    return Manifest(cutoff=_as_date(raw["cutoff"]), sources=tuple(sources))


def element_text(node: Tag) -> str:
    """Visible text with line breaks kept: <br> ends a line, block elements end a paragraph, <pre> keeps its own."""
    parts: list[str] = []

    def walk(el, pre: bool) -> None:
        for child in el.children:
            if isinstance(child, NavigableString):
                if isinstance(child, PreformattedString):  # comments, doctype, CDATA
                    continue
                parts.append(str(child) if pre else re.sub(r"\s+", " ", str(child)))
            elif isinstance(child, Tag):
                if child.name in ("script", "style", "noscript"):
                    continue
                if child.name == "br":
                    parts.append("\n")
                    continue
                block = child.name in BLOCK_TAGS or child.name in HEADINGS
                if block:
                    parts.append("\n\n")
                walk(child, pre or child.name == "pre")
                if block:
                    parts.append("\n\n")

    walk(node, node.name == "pre")
    return normalize_text("".join(parts))


def normalize_text(text: str) -> str:
    """Trim every line, turn non-breaking spaces into spaces, keep at most one blank line between stanzas."""
    text = text.replace("\xa0", " ").replace("\r", "")
    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


HEADING_MARK = "\x00heading\x00"


def _split_headings(container: Tag) -> list[tuple[str | None, str]]:
    """Split a container into (title, text) poems at its headings.

    Replace each heading by a marker line, render the whole container once (so <br> between loose text keeps
    working), then cut at the markers.
    """
    for heading in container.find_all(list(HEADINGS)):
        title = element_text(heading).replace("\n", " ")
        heading.clear()
        heading.name = "p"  # a block, so the marker ends up on a line of its own
        heading.append(HEADING_MARK + title)
    poems: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in element_text(container).split("\n"):
        if line.startswith(HEADING_MARK):
            poems.append((line.removeprefix(HEADING_MARK).strip() or None, []))
        else:
            poems[-1][1].append(line)
    return [(title, normalize_text("\n".join(lines))) for title, lines in poems if "".join(lines).strip()]


def _split_separator(text: str, separator: str) -> list[str]:
    pattern = re.compile(separator)
    chunks, current = [], []
    for line in text.split("\n"):
        if pattern.search(line):
            chunks.append("\n".join(current))
            current = []
        else:
            current.append(line)
    chunks.append("\n".join(current))
    return [normalize_text(c) for c in chunks if c.strip()]


def extract(source: Source, page: PageSpec, html: str, captured: date | None) -> list[Candidate]:
    """Poem candidates on one page, each dated by the earlier of the known publication date and the capture date."""
    soup = BeautifulSoup(html, "html.parser")
    page_title = soup.title.get_text(strip=True) if soup.title else None
    dates = [d for d in (page.date, captured) if d is not None]
    when = min(dates) if dates else None

    if source.pattern:
        fragments = re.findall(source.pattern, html, flags=re.DOTALL)
        matches = [BeautifulSoup(f"<div>{f}</div>", "html.parser").div for f in fragments]
    else:
        matches = soup.select(source.selector or "")
    for match in matches:
        for selector in source.exclude:
            for node in match.select(selector):
                node.decompose()

    found: list[tuple[str | None, str]] = []
    for match in matches:
        if source.split == "headings":
            found.extend(_split_headings(match))
        elif source.split == "separator":
            found.extend((None, chunk) for chunk in _split_separator(element_text(match), source.separator or ""))
        else:
            found.append((None, element_text(match)))
    return [
        Candidate(source_id=source.id, url=page.url, text=text, title=title, page_title=page_title, date=when)
        for title, text in found
        if text
    ]
