import json
from datetime import date

from sintbench.human import collection as collection_module
from sintbench.human.collection import build, load_carried, save, summary
from sintbench.human.fetch import FetchError, Page
from sintbench.human.parse import Manifest, PageSpec, Source

POEM = """Sinterklaas zat te denken in zijn boek,
naar een cadeautje voor Jan ging hij op zoek.
Jan komt altijd te laat op zijn werk,
de Sint vindt dat niet zo sterk.
Daarom krijgt hij van de Sint een klok,
die tikt de hele dag: tik tak tok."""

PAGES = {
    "http://a/1": "<div class=p>{}</div><div class=p>Kort<br>gedicht</div>".format(POEM.replace("\n", "<br>")),
    "http://b/1": "<div class=p>{}</div>".format(POEM.replace("Jan", "Kees").replace("\n", "<br>")),
}


def fake_fetch(url, *, snapshot=None, offline=False):
    if url not in PAGES:
        raise FetchError(f"{url}: HTTP 404")
    captured = date(2008, 12, 1) if url.startswith("http://a") else date(2016, 12, 1)
    return Page(url=url, final_url=url, html=PAGES[url], captured=captured)


def manifest() -> Manifest:
    def src(sid, *urls):
        return Source(id=sid, kind="site", pages=tuple(PageSpec(u) for u in urls), selector="div.p")

    return Manifest(
        cutoff=date(2022, 12, 1), sources=(src("a", "http://a/1", "http://a/missing"), src("b", "http://b/1"))
    )


def test_build_filters_dedups_and_reports(monkeypatch) -> None:
    monkeypatch.setattr(collection_module, "fetch", fake_fetch)
    result, reports = build(manifest())
    assert [p["source_id"] for p in result["poems"]] == ["a"]
    kept = result["poems"][0]
    assert kept["scheme"] == "AABB" and kept["lines"] == 6 and kept["date"] == "2008-12-01"
    reasons = {r["source_id"]: r["reason"] for r in result["rejected"]}
    assert reasons["b"].startswith("duplicate of a-")
    assert reports["a"].pages == 2 and reports["a"].failed_pages == 1 and reports["a"].candidates == 2
    assert reports["a"].rejected == {"line count": 1}
    assert reports["b"].rejected == {"duplicate": 1}
    assert summary(result)["scheme"] == {"AABB": 1}


def test_manual_decisions_survive_rebuild(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(collection_module, "fetch", fake_fetch)
    path = tmp_path / "human.json"
    first, _ = build(manifest())
    first["poems"][0]["manual"] = {"keep": False, "note": "copied from a book"}
    dup = next(r for r in first["rejected"] if r["source_id"] == "b")
    dup["manual"] = {"keep": True, "note": "different enough"}
    save(first, path)
    assert len(load_carried(path)) == 2

    second, reports = build(manifest(), previous=path)
    assert [p["source_id"] for p in second["poems"]] == ["b"]
    assert reports["a"].rejected["manual"] == 1
    assert json.loads(path.read_text())["poems"][0]["manual"]["note"] == "copied from a book"


def test_selector_matching_nothing_is_reported(monkeypatch, caplog, tmp_path) -> None:
    monkeypatch.setattr(collection_module, "fetch", fake_fetch)
    empty = Manifest(cutoff=date(2022, 12, 1), sources=(Source("c", "site", (PageSpec("http://a/1"),), "div.none"),))
    result, reports = build(empty)
    assert result["poems"] == [] and reports["c"].candidates == 0
    assert "matched nothing" in caplog.text
    assert load_carried(tmp_path / "missing.json") == {}


def test_labels_survive_rebuild_and_drop_non_surprise_poems(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(collection_module, "fetch", fake_fetch)
    path = tmp_path / "human.json"
    first, _ = build(manifest())
    first["poems"][0]["label"] = {"surprise_poem": False, "clean": True, "recipient": "Jan", "roast_level": 1}
    save(first, path)
    second, reports = build(manifest(), previous=path)
    assert second["poems"] == []
    assert reports["a"].rejected["not a surprise poem (label)"] == 1
    assert second["rejected"][0]["recipient"] == "Jan"


def test_split_kept_respects_manual_keep() -> None:
    from sintbench.human.collection import split_kept

    keep = {"auto_keep": False, "reason": "4 lines", "manual": {"keep": True}}
    drop = {"auto_keep": True, "reason": None, "manual": None, "label": None}
    assert split_kept([keep, drop]) == ([keep, drop], [])
