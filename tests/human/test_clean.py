from datetime import date

import pytest

from sintbench.human.clean import (
    TEMPLATE,
    best_scheme,
    deduplicate,
    dutch_share,
    judge,
    poem_id,
    strip_sign_off,
    trim_chat,
)
from sintbench.human.parse import Candidate

CUTOFF = date(2022, 12, 1)
POEM = """Sinterklaas zat te denken in zijn boek,
naar een cadeautje voor Jan ging hij op zoek.
Jan komt altijd te laat op zijn werk,
de Sint vindt dat niet zo sterk.
Daarom krijgt hij van de Sint een klok,
die tikt de hele dag: tik tak tok.

Sint en Piet"""


def cand(text: str = POEM, when: date | None = date(2015, 12, 1), title: str | None = None) -> Candidate:
    return Candidate(source_id="s", url="u", text=text, title=title, date=when)


def test_strip_sign_off() -> None:
    text, sign_off = strip_sign_off(POEM)
    assert sign_off == "Sint en Piet"
    assert text.endswith("tik tak tok.")
    assert strip_sign_off("Een regel\nnog een regel") == ("Een regel\nnog een regel", None)


def test_good_poem_is_kept_with_aabb() -> None:
    verdict = judge(cand(), CUTOFF)
    assert verdict.keep, verdict.reason
    assert verdict.scheme == "AABB"
    assert verdict.lines == 6
    assert verdict.sign_off == "Sint en Piet"


def test_rejections() -> None:
    assert judge(cand(when=None), CUTOFF).reason == "date unknown"
    assert "after cutoff" in judge(cand(when=date(2023, 12, 1)), CUTOFF).reason
    assert judge(cand(POEM.replace("Jan", "[naam]")), CUTOFF).reason == "template with blanks"
    assert judge(cand("Kort\ngedicht"), CUTOFF).reason == "2 lines"
    english = "\n".join(["The quick brown fox jumps over Sinterklaas"] * 6)
    assert judge(cand(english), CUTOFF).reason == "not Dutch"
    unrelated = "\n".join(["De zon gaat onder in het westen en het is stil"] * 6)
    assert judge(cand(unrelated), CUTOFF).reason == "no Sinterklaas words"


def test_best_scheme_prefers_abab_when_cross_rhymed() -> None:
    lines = ["Hier is Piet", "met een boek", "hij ziet je niet", "en gaat op zoek"]
    assert best_scheme(lines) == ("ABAB", 1.0)


def test_dutch_share() -> None:
    assert dutch_share(POEM) > 0.12
    assert dutch_share("the cat sat on the mat") == 0


def test_poem_id_ignores_punctuation_and_case() -> None:
    assert poem_id("s", "Hallo, Sint!") == poem_id("s", "hallo sint")
    assert poem_id("s", "a") != poem_id("t", "a")


def test_deduplicate_keeps_earliest() -> None:
    copy = POEM.replace("Jan", "Kees")
    dupes = deduplicate([("late", copy, date(2018, 1, 1)), ("early", POEM, date(2010, 1, 1)), ("other", "x y z", None)])
    assert dupes == {"late": "early"}


@pytest.mark.parametrize(
    "text",
    [
        "Lieve [naam],",
        "Beste ......,",
        "....(zus) woont",
        "Doen wij (naam) haar",
        "<...naam...> een",
        "die *naam*",
        ">naam< moet",
        "Voor NAAM",
    ],
)
def test_template_blanks(text) -> None:
    assert TEMPLATE.search(text)


@pytest.mark.parametrize(
    "text",
    [
        "in hemels naam een wekker",
        "hulp nodig.... Ik wil",
        "die naam alweer vergeten",
        "Liefs, xxx Sint",
        "En toen... niets",
    ],
)
def test_not_template_blanks(text) -> None:
    assert not TEMPLATE.search(text)


def test_trim_chat_around_forum_poem() -> None:
    post = "nog eentje voor de vriend van mijn zus:\n\nBeste Eelco,\n\n" + POEM.rsplit("\n\n", 1)[0]
    post += "\n\nWat vinden jullie ervan? Tips zijn welkom"
    trimmed = trim_chat(post)
    assert trimmed.startswith("Beste Eelco,\n\nSinterklaas zat")
    assert trimmed.endswith("tik tak tok.")
    assert trim_chat("geen rijm hier\n\nook niet hier") == "geen rijm hier\n\nook niet hier"
    assert judge(cand(post), CUTOFF, trim=True).text == trimmed
