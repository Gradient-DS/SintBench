import pytest

from sintbench.rules import clean_poem, line_details, score_rules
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


VERSE = """Lieve Sanne, zo hoorde de Sint van zijn Piet,
bij de stand-up 's ochtends zien wij jou vaak niet.
Het team staat al klaar en de koffie is op,
en dan kom jij pas binnen, in volle galop.

Ook je plant ging alweer voor de derde keer dood,
geen druppel gekregen, zijn dorst was te groot.
Dit cadeau tikt en rinkelt en jaagt je uit bed,
dan ben jij op tijd en wordt je plant nog gered."""


@pytest.mark.parametrize(
    ("poem", "dropped"),
    [
        (VERSE, 0),
        ("Een gedicht voor Sanne\n\n" + VERSE, 1),
        ("**Voor Sanne**\n\n" + VERSE, 1),
        ("Hier is het gedicht:\n\n" + VERSE, 1),
        ("Aan Sanne,\n\n" + VERSE + "\n\nSint en Piet", 2),
        (VERSE.replace("\n\n", "\n\n---\n\n"), 0),
        (VERSE + "\n\nSint en Piet", 1),
    ],
)
def test_extra_lines_around_the_poem_do_not_shift_the_stanzas(poem, dropped):
    scores = score_rules(poem, "AABB", lines_asked=8)
    assert scores.rhyme.score == 1 and scores.length.score == 1
    assert scores.dropped == dropped and scores.lines_written == 8 + dropped
    assert len(scores.lines) == 8


def test_missing_lines_count_as_failed_pairs():
    half = "\n".join(VERSE.splitlines()[:4])
    assert score_rules(half, "AABB").rhyme.score == 1  # without a requested count the poem is scored as it is
    scores = score_rules(half, "AABB", lines_asked=8)
    assert scores.rhyme.score == pytest.approx(0.5) and scores.length.score == pytest.approx(0.5)
    assert scores.lines_written == 4 and scores.dropped == 0
    assert len(line_details(scores)) == 8


def test_clean_poem_removes_closed_reasoning_and_fences():
    assert clean_poem("<think>\nplan: A B\n</think>\n\nregel een\nregel twee") == "regel een\nregel twee"
    assert clean_poem("plan zonder begin</think>regel een") == "regel een"
    assert clean_poem("```\nregel een\nregel twee\n```") == "regel een\nregel twee"
    assert clean_poem("regel een\nregel twee") == "regel een\nregel twee"


def test_clean_poem_gives_up_on_reasoning_without_an_end():
    assert clean_poem("<|channel>thought\nLine 1 ... Correct.Lieve Sanne, je bent laat") == ""
    assert clean_poem("<think>\nik denk nog") == ""
