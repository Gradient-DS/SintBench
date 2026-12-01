from sintbench.rules import line_details, score_rules
from sintbench.rules.rhyme import RhymeKind

POEM = """Sinterklaas zat in zijn boek te lezen,
wie er dit jaar braaf was geweest.
Hij keek naar Piet en zag het meteen,
die at het snoepgoed op in zijn eentje alleen."""


def test_score_rules_combines_rhyme_and_length():
    scores = score_rules(POEM, "AABB")
    assert len(scores.lines) == 4
    assert len(scores.rhyme.required) == 2
    assert len(scores.length.pairs) == 2


def test_line_details_marks_partners_and_free_lines():
    details = line_details(score_rules(POEM, "AxBB"))
    assert [d.letter for d in details] == ["A", "x", "B", "B"]
    assert details[1].kind is None and details[1].partner is None
    assert details[2].partner == 4 and details[3].partner == 3
    assert details[2].kind == RhymeKind.PERFECT
    assert all(d.syllables > 0 for d in details)


def test_line_details_shows_best_partner_in_aaaa():
    poem = "ik zag een kat\nik zag een rat\nik zag een boom\nik zag een mat"
    details = line_details(score_rules(poem, "AAAA"))
    assert details[2].kind == RhymeKind.NONE
    assert details[0].kind == RhymeKind.PERFECT
