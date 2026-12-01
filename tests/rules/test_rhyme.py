import pytest

from sintbench.rules.rhyme import (
    LineEnding,
    Phone,
    RhymeKind,
    _normalize_ee_before_r,
    _parse,
    _suffix_match,
    line_ending,
    normalize_words,
    rhymes,
)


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


@pytest.mark.parametrize(
    ("kind", "counts"),
    [(RhymeKind.PERFECT, True), (RhymeKind.NEAR, True), (RhymeKind.IDENTICAL, False), (RhymeKind.NONE, False)],
)
def test_which_kinds_count_as_rhyme(kind: RhymeKind, counts: bool) -> None:
    assert kind.rhymes is counts


def test_rhyme_result_exposes_both_endings() -> None:
    result = rhymes("Hier is Piet", "hij ziet het niet")
    assert result.rhymes and not result.stress_mismatch
    assert result.a.rhyme_words == ("piet",) and result.b.rhyme_words == ("niet",)


def test_ipa_marks_the_rime_in_brackets() -> None:
    ending = line_ending("dat weet je")
    assert ending.ipa == "dɑt ʋ[ˈeːt jə]"
    assert ending.symbols[-len(ending.rime) :] == ending.rime


def test_line_without_words() -> None:
    ending = line_ending("...")
    assert ending.words == () and ending.phones == ()
    assert ending.rhyme_index is None and ending.rime == () and ending.rhyme_words == ()
    assert ending.ipa == ""


def test_ending_without_vowel_uses_last_word() -> None:
    ending = LineEnding(words=("pst",), phones=(Phone("p", False, 0), Phone("s", False, 0)), rhyme_index=None)
    assert ending.rhyme_words == ("pst",)
    assert ending.rime == ()
    assert ending.ipa == "ps"


def test_rhyme_words_fall_back_when_words_are_unaligned() -> None:
    ending = LineEnding(words=("een", "twee"), phones=(Phone("eː", True, -1),), rhyme_index=0)
    assert ending.rhyme_words == ("twee",)


def test_parse_skips_bare_stress_marks_and_splits_palatalized_consonants() -> None:
    phones = _parse("ˈ m ɑ r ɣ ˈɪː tʲ ə", 1)
    assert [p.symbol for p in phones] == ["m", "ɑ", "r", "ɣ", "eː", "t", "j", "ə"]
    assert phones[4].stressed and all(p.word == 0 for p in phones)


def test_parse_marks_words_as_unaligned_when_counts_differ() -> None:
    phones = _parse("p iː t | n iː t", 3)
    assert {p.word for p in phones} == {-1}


def test_parse_applies_symbol_equivalents() -> None:
    assert [p.symbol for p in _parse("l ɒ p t ɔː r", 1)] == ["l", "ɔ", "p", "t", "oː", "r"]


def test_short_i_before_r_becomes_ee() -> None:
    phones = [Phone("ɪ", True, 0), Phone("r", False, 0), Phone("ɪ", False, 0)]
    assert [p.symbol for p in _normalize_ee_before_r(phones)] == ["eː", "r", "ɪ"]


def test_suffix_match_needs_a_full_vowel_at_the_start() -> None:
    other = LineEnding(words=("x",), phones=tuple(Phone(s, False, 0) for s in ("m", "ə", "n")), rhyme_index=1)
    assert not _suffix_match(("ə", "n"), other)
    assert not _suffix_match((), other)
    assert not _suffix_match(("a", "m", "ə", "n"), other)
    full = LineEnding(words=("x",), phones=tuple(Phone(s, False, 0) for s in ("m", "a", "n")), rhyme_index=1)
    assert _suffix_match(("a", "n"), full)


@pytest.mark.parametrize(("a", "b"), [("weet je", "Margreetje"), ("Spanje", "oranje"), ("Kevin", "begin")])
def test_stress_mismatch_is_reported(a: str, b: str) -> None:
    result = rhymes(a, b)
    assert result.kind == RhymeKind.PERFECT and result.stress_mismatch
