from datetime import date

import httpx
import pytest

from sintbench.human import fetch as fetch_module
from sintbench.human.fetch import FetchError, capture_date, fetch, wayback_url


def test_wayback_helpers() -> None:
    url = wayback_url("http://example.nl/a", "20101201")
    assert url == "https://web.archive.org/web/20101201id_/http://example.nl/a"
    assert capture_date("https://web.archive.org/web/20091130120000id_/http://example.nl/a") == date(2009, 11, 30)
    assert capture_date("http://example.nl/a") is None


def test_fetch_uses_capture_date_and_cache(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        final = "https://web.archive.org/web/20231201000000id_/http://example.nl/a"  # closest capture is too new
        return httpx.Response(200, text="<p>hoi</p>", request=httpx.Request("GET", final))

    monkeypatch.setattr(fetch_module.httpx, "get", fake_get)
    monkeypatch.setattr(fetch_module, "DELAY_SECONDS", 0)
    page = fetch("http://example.nl/a", snapshot="2015", cache_dir=tmp_path)
    assert page.captured == date(2023, 12, 1)
    assert not page.cached

    again = fetch("http://example.nl/a", snapshot="2015", cache_dir=tmp_path, offline=True)
    assert again.cached and again.html == "<p>hoi</p>" and again.captured == date(2023, 12, 1)
    assert len(calls) == 1

    with pytest.raises(FetchError, match="offline"):
        fetch("http://example.nl/b", cache_dir=tmp_path, offline=True)


def test_robots_and_http_errors(tmp_path, monkeypatch) -> None:
    def fake_get(url, **kw):
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n", request=httpx.Request("GET", url))
        if "boom" in url:
            raise httpx.ConnectError("refused")
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(fetch_module.httpx, "get", fake_get)
    monkeypatch.setattr(fetch_module, "DELAY_SECONDS", 0)
    fetch_module._robots.cache_clear()
    assert fetch_module.allowed("https://web.archive.org/web/2010/http://site.nl/private/x")
    with pytest.raises(FetchError, match="robots"):
        fetch("http://site.nl/private/x", cache_dir=tmp_path)
    with pytest.raises(FetchError, match="404"):
        fetch("http://site.nl/open", cache_dir=tmp_path)
    monkeypatch.setattr(fetch_module, "RETRIES", 1)
    monkeypatch.setattr(fetch_module, "BACKOFF_SECONDS", 0)
    with pytest.raises(FetchError, match="refused after 1 retries"):
        fetch("http://site.nl/boom", cache_dir=tmp_path)


def test_unreadable_robots_counts_as_allowed(monkeypatch) -> None:
    def fake_get(url, **kw):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(fetch_module.httpx, "get", fake_get)
    fetch_module._robots.cache_clear()
    assert fetch_module.allowed("http://down.nl/page")
    fetch_module._robots.cache_clear()


def test_wait_turn_sleeps_between_requests(monkeypatch) -> None:
    slept = []
    monkeypatch.setattr(fetch_module.time, "sleep", slept.append)
    monkeypatch.setattr(fetch_module, "DELAY_SECONDS", 5)
    fetch_module._wait_turn("slow.nl")
    fetch_module._wait_turn("slow.nl")
    assert len(slept) == 1 and 0 < slept[0] <= 5


def test_decode() -> None:
    from sintbench.human.fetch import decode

    latin = "<meta charset=iso-8859-1><p>één “Sint”</p>".encode("cp1252")
    assert "één “Sint”" in decode(latin, None)
    assert decode("één".encode(), None) == "één"
    assert decode("één".encode("cp1252"), None) == "één"  # undeclared, not UTF-8
    assert decode("één".encode(), "utf-8") == "één"
    assert decode(b"\x81", "bogus-charset") == "�"


def test_retries_rate_limits_then_succeeds(tmp_path, monkeypatch) -> None:
    answers = iter([httpx.ConnectError(""), 503, 200])

    def fake_get(url, **kw):
        item = next(answers)
        if isinstance(item, Exception):
            raise item
        return httpx.Response(item, text="<p>ok</p>", request=httpx.Request("GET", url))

    monkeypatch.setattr(fetch_module.httpx, "get", fake_get)
    monkeypatch.setattr(fetch_module, "BACKOFF_SECONDS", 0)
    monkeypatch.setattr(fetch_module, "HOST_DELAY_SECONDS", {})
    monkeypatch.setattr(fetch_module, "DELAY_SECONDS", 0)
    assert fetch("https://web.archive.org/web/2010id_/http://x.nl", cache_dir=tmp_path).html == "<p>ok</p>"
