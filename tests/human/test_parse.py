from datetime import date

import pytest

from sintbench.human.parse import ManifestError, PageSpec, Source, element_text, extract, load_manifest

PAGE = """<html><head><title>Gedichten</title></head><body>
<div class="post"><h2>Voor Jan</h2><p>Regel een,<br>regel twee.</p><p>Regel drie<br/>regel vier.</p>
<h2>Voor Els</h2><p>Andere regel<br>nog een</p><!-- reclame --></div>
<div class="poem">Een<br>Twee<script>x()</script></div><div class="poem">Drie<br>&nbsp;Vier</div>
<pre class="many">Eerste gedicht
regel twee
***
Tweede gedicht
regel twee</pre>
</body></html>"""


def source(**kw) -> Source:
    return Source(**({"id": "s", "kind": "site", "pages": (), "selector": "div.poem"} | kw))


def test_element_text_keeps_breaks_and_stanzas() -> None:
    from bs4 import BeautifulSoup

    post = BeautifulSoup(PAGE, "html.parser").select_one("div.post")
    text = element_text(post)
    assert "Regel een,\nregel twee.\n\nRegel drie\nregel vier." in text
    assert "reclame" not in text


def test_extract_element_split_and_date() -> None:
    page = PageSpec(url="http://x", date=date(2012, 1, 1))
    found = extract(source(), page, PAGE, captured=date(2010, 5, 1))
    assert [c.text for c in found] == ["Een\nTwee", "Drie\nVier"]
    assert found[0].date == date(2010, 5, 1)  # earliest evidence wins
    assert found[0].page_title == "Gedichten"


def test_extract_headings_split() -> None:
    found = extract(source(selector="div.post", split="headings"), PageSpec(url="u"), PAGE, captured=None)
    assert [c.title for c in found] == ["Voor Jan", "Voor Els"]
    assert found[0].text == "Regel een,\nregel twee.\n\nRegel drie\nregel vier."
    assert found[0].date is None


def test_extract_separator_split() -> None:
    src = source(selector="pre.many", split="separator", separator=r"^\*{3,}$")
    found = extract(src, PageSpec(url="u"), PAGE, captured=None)
    assert [c.text.split("\n")[0] for c in found] == ["Eerste gedicht", "Tweede gedicht"]


def test_manifest_defaults_and_validation(tmp_path) -> None:
    path = tmp_path / "m.yaml"
    path.write_text(
        "cutoff: 2022-12-01\nsources:\n"
        "  - id: a\n    kind: forum\n    snapshot: '2010'\n    selector: p\n    trim: true\n"
        "    pages: [http://a, {url: http://b, snapshot: '2015', date: 2014-12-01}]\n"
    )
    manifest = load_manifest(path)
    assert manifest.cutoff == date(2022, 12, 1)
    assert manifest.sources[0].trim
    a, b = manifest.sources[0].pages
    assert (a.snapshot, a.date) == ("2010", None)
    assert (b.snapshot, b.date) == ("2015", date(2014, 12, 1))

    path.write_text("cutoff: 2022-12-01\nsources:\n  - {id: a, kind: blog, selector: p, pages: [u]}\n")
    with pytest.raises(ManifestError, match="kind"):
        load_manifest(path)


@pytest.mark.parametrize(
    ("body", "match"),
    [
        ("  - {id: a, kind: site, selector: p}\n", "malformed"),
        ("  - {id: a, kind: site, selector: p, pages: [u]}\n  - {id: a, kind: site, selector: p, pages: [u]}\n", "dup"),
        ("  - {id: a, kind: site, selector: p, pages: [u], split: words}\n", "split"),
        ("  - {id: a, kind: site, selector: p, pages: [u], split: separator}\n", "separator regex"),
    ],
)
def test_manifest_errors(tmp_path, body, match) -> None:
    path = tmp_path / "m.yaml"
    path.write_text("cutoff: 2022-12-01\nsources:\n" + body)
    with pytest.raises(ManifestError, match=match):
        load_manifest(path)


def test_headings_split_keeps_loose_text_and_drops_empty_intro() -> None:
    html = "<div><h3>Een</h3>losse tekst<br>regel<h3>Leeg</h3></div>"
    found = extract(source(selector="div", split="headings"), PageSpec(url="u"), html, captured=None)
    assert [(c.title, c.text) for c in found] == [("Een", "losse tekst\nregel")]


def test_pattern_exclude_and_wayback_pages(tmp_path) -> None:
    html = "<td>kop<!-- start -->Regel een<br>regel twee<span class=ad>reclame</span><!-- end --></td>"
    src = source(selector=None, pattern=r"<!-- start -->(.*?)<!-- end -->", exclude=("span.ad",))
    assert [c.text for c in extract(src, PageSpec(url="u"), html, captured=None)] == ["Regel een\nregel twee"]

    path = tmp_path / "m.yaml"
    path.write_text(
        "cutoff: 2022-12-01\nsources:\n  - id: a\n    kind: site\n    pattern: x(.*)\n"
        "    pages: ['https://web.archive.org/web/20130517004638id_/http://s.nl/a.php?jr=2006&g=1']\n"
    )
    (page,) = load_manifest(path).sources[0].pages
    assert (page.url, page.snapshot) == ("http://s.nl/a.php?jr=2006&g=1", "20130517004638")

    path.write_text("cutoff: 2022-12-01\nsources:\n  - {id: a, kind: site, pages: [u]}\n")
    with pytest.raises(ManifestError, match="either"):
        load_manifest(path)
