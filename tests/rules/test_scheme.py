import pytest

from sintbench.rules.scheme import detect_scheme, poem_lines, score_scheme, scoring_scheme

AABB = [
    "Sint zat te denken in zijn boek,",
    "naar een cadeau ging hij op zoek.",
    "Het werd een klok,",
    "want je bent laat, dat weet je.",
]


def test_aabb_scores_required_and_forbidden_pairs() -> None:
    score = score_scheme(AABB, "AABB")
    assert [(p.i, p.j) for p in score.required] == [(0, 1), (2, 3)]
    assert len(score.forbidden) == 4
    assert score.required_score == pytest.approx(0.5)
    assert not score.exact


def test_wrong_scheme_scores_zero() -> None:
    lines = ["Hier is Piet", "met een boek", "hij ziet je niet", "en gaat op zoek"]
    assert score_scheme(lines, "AABB").score == 0
    assert score_scheme(lines, "ABAB").score == 1


def test_free_lines_are_ignored() -> None:
    lines = ["Lieve Jan", "hier is Piet", "de Sint kan", "het ook niet"]
    score = score_scheme(lines, "xAxA")
    assert [(p.i, p.j) for p in score.required] == [(1, 3)]
    assert not score.forbidden


def test_poem_lines_drops_salutation_only_when_alone() -> None:
    assert poem_lines("Lieve Noor,\n\nDe Sint weet het\nheel goed") == ["De Sint weet het", "heel goed"]
    assert poem_lines("Lieve Berend, de Sint weet het al lang:\nvoor wind") == [
        "Lieve Berend, de Sint weet het al lang:",
        "voor wind",
    ]


def test_empty_scheme_raises() -> None:
    with pytest.raises(ValueError, match="scheme must not be empty"):
        score_scheme(AABB, "  ")


def test_scheme_without_pairs_scores_zero() -> None:
    score = score_scheme(AABB, "ABCD")
    assert not score.required
    assert score.required_score == 0 and score.score == 0
    assert len(score.forbidden) == 6


def test_scheme_without_forbidden_pairs_has_no_violations() -> None:
    score = score_scheme(["hier is Piet", "hij ziet je niet"], "AA")
    assert not score.forbidden
    assert score.violation_rate == 0
    assert score.score == 1 and score.exact


def test_perfect_rhyme_between_different_letters_is_a_violation() -> None:
    lines = ["hier is Piet", "hij ziet je niet", "daar is Piet", "die ziet het niet"]
    score = score_scheme(lines, "AABB")
    assert score.violations and score.violation_rate > 0
    assert score.score < score.required_score


def test_scheme_repeats_and_handles_incomplete_last_stanza() -> None:
    lines = ["hier is Piet", "hij ziet je niet", "daar is de Sint", "die alles vindt", "nog een regel"]
    score = score_scheme(lines, "AABB")
    assert [(p.i, p.j) for p in score.required] == [(0, 1), (2, 3)]
    assert len(score.lines) == 5


def test_poem_lines_keeps_salutation_when_asked() -> None:
    assert poem_lines("Lieve Noor,\nDe Sint weet het", drop_salutation=False) == ["Lieve Noor,", "De Sint weet het"]
    assert poem_lines("") == []


@pytest.mark.parametrize(
    ("scheme", "scoring"),
    [
        ("AABB", "AABB"),
        ("ABCB", "xBxB"),
        ("ABBCCDD", "xBBCCDD"),  # an opening line, then couplets
        ("xAABB", "xAABB"),  # free lines stay free
        (" ABAB ", "ABAB"),
    ],
)
def test_scoring_scheme_frees_unpaired_letters(scheme, scoring):
    assert scoring_scheme(scheme) == scoring


@pytest.mark.parametrize("scheme", ["", "AA BB", "AABB1", "AA-BB"])
def test_scoring_scheme_rejects_anything_but_letters(scheme):
    with pytest.raises(ValueError, match="letters only"):
        scoring_scheme(scheme)


PIET = ["hier is Piet", "hij ziet je niet", "wat een verdriet"]
BOOM = ["een mooie boom", "het is een droom", "langs de zoom"]
LOOS = "geen rijm op dit woord"


@pytest.mark.parametrize(
    ("lines", "scheme", "score"),
    [
        ([PIET[0], PIET[1], BOOM[0], BOOM[1]], "AABB", 1),
        ([PIET[0], BOOM[0], PIET[1], BOOM[1]], "ABAB", 1),
        ([*PIET, *BOOM], "AAABBB", 1),
        ([PIET[0], PIET[1], LOOS, BOOM[0], BOOM[1]], "AAxBB", 0.8),
        ([PIET[0], BOOM[0], BOOM[1], PIET[1]], "xAAx", 0.5),  # enclosed rhyme is further than two lines apart
        ([LOOS], "x", 0),
    ],
)
def test_detect_scheme_wants_a_partner_nearby_for_every_line(lines, scheme, score) -> None:
    detected = detect_scheme(lines)
    assert detected.scheme == scheme
    assert detected.score == pytest.approx(score)
