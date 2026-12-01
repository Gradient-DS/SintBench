import pytest

from sintbench.rules.scheme import poem_lines, score_scheme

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
