import pytest

from sintbench.rules.rhyme import RhymeKind, line_ending, normalize_words, rhymes


@pytest.mark.parametrize(
    ("a", "b", "kind"),
    [
        ("Piet", "niet", RhymeKind.PERFECT),
        ("lopen", "kopen", RhymeKind.PERFECT),
        ("weet je", "Margreetje", RhymeKind.PERFECT),
        ("klopt het", "gestopt het", RhymeKind.PERFECT),
        ("wij", "zei", RhymeKind.PERFECT),
        ("hond", "bont", RhymeKind.PERFECT),
        ("cadeau", "bureau", RhymeKind.PERFECT),
        ("boom", "boot", RhymeKind.NEAR),
        ("goed", "goed", RhymeKind.IDENTICAL),
        ("Spaanse kust", "tijd voor wat rust", RhymeKind.PERFECT),
        ("terug", "vlug", RhymeKind.PERFECT),
        ("voor", "door", RhymeKind.PERFECT),
        ("lopen", "zitten", RhymeKind.NONE),
        ("vrijheid", "gezondheid", RhymeKind.NONE),
        ("denk je", "dank je", RhymeKind.NONE),
    ],
)
def test_rhyme_kinds(a: str, b: str, kind: RhymeKind) -> None:
    assert rhymes(a, b).kind == kind


def test_full_lines_use_line_end() -> None:
    result = rhymes("Sint zat te denken in zijn grote boek,", "naar een cadeautje voor jou ging hij op zoek.")
    assert result.kind == RhymeKind.PERFECT


def test_identical_does_not_count_as_rhyme() -> None:
    assert not rhymes("dat is fijn", "ook heel fijn").rhymes


def test_rime_skips_trailing_clitic() -> None:
    assert "".join(line_ending("dat weet je").rime) == "eːtjə"


def test_normalize_keeps_elisions() -> None:
    assert normalize_words("Hij pakt 't, en z’n tas!") == ["hij", "pakt", "'t", "en", "z'n", "tas"]


def test_empty_line_does_not_rhyme() -> None:
    assert rhymes("", "Piet").kind == RhymeKind.NONE
