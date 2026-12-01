from collections import Counter
from dataclasses import replace

import pytest

from sintbench.challenges import (
    Challenge,
    ChallengeError,
    Gift,
    Recipient,
    describe_scheme,
    load_challenges,
    render_prompt,
    validate,
)

EXAMPLE = Challenge(
    id="sb-999",
    category="classic",
    recipient=Recipient(name="Sanne", relation="collega"),
    traits=("komt altijd te laat", "laat planten doodgaan"),
    gift=Gift(item="wekker", hide=True),
    rhyme_scheme="AABB",
    lines=8,
    roast_level=1,
)


def test_challenge_set_is_valid_and_matches_design_distribution():
    challenges = load_challenges()
    assert len(challenges) == 50
    assert Counter(c.category for c in challenges) == {
        "classic": 14,
        "office": 8,
        "child": 6,
        "scheme": 10,
        "constraint": 8,
        "long": 4,
    }
    assert all(c.roast_level == 0 for c in challenges if c.category == "child")


def test_lookup_by_id():
    assert load_challenges()["sb-001"].recipient.name == "Sanne"
    with pytest.raises(KeyError):
        load_challenges()["sb-000"]


@pytest.mark.parametrize(
    "change, problem",
    [
        ({"lines": 10}, "don't divide"),
        ({"roast_level": 5}, "roast level"),
        ({"category": "haiku"}, "unknown category"),
        ({"acrostic": "SINT"}, "acrostic"),
        ({"gift": Gift(item="een wekker", hide=True)}, "single word"),
        ({"traits": ("one",)}, "2-4 traits"),
        ({"traits": ("a", "b", "c", "d", "e")}, "2-4 traits"),
        ({"id": "challenge-1"}, "id should look like sb-001"),
        ({"rhyme_scheme": "AxAx"}, "letters only"),
        ({"rhyme_scheme": "AB-AB"}, "letters only"),
        ({"must_include": ("Wekker", "koffie")}, "hidden gift is also a required word"),
    ],
)
def test_validate_catches_problems(change, problem):
    assert validate(EXAMPLE) == []
    problems = validate(replace(EXAMPLE, **change))
    assert any(problem in p for p in problems), problems


def test_validate_reports_every_problem():
    assert len(validate(replace(EXAMPLE, id="x", category="haiku", roast_level=9))) == 3


RECORD = """- id: {id}
  category: classic
  recipient: {{name: Sanne, relation: collega}}
  traits: [komt altijd te laat, laat planten doodgaan]
  gift: {{item: wekker, hide: true}}
  rhyme_scheme: AABB
  lines: 8
  roast_level: 1
"""


def write(tmp_path, text: str):
    path = tmp_path / "challenges.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_small_file_and_iterate(tmp_path):
    challenges = load_challenges(write(tmp_path, RECORD.format(id="sb-001") + RECORD.format(id="sb-002")))
    assert len(challenges) == 2
    assert [c.id for c in challenges] == ["sb-001", "sb-002"]
    assert challenges["sb-002"].gift == Gift("wekker", hide=True)
    assert challenges.path == tmp_path / "challenges.yaml"


@pytest.mark.parametrize(
    "text, problem",
    [
        ("- {id: sb-001, category: classic}\n", "sb-001: malformed record"),
        ("- {category: classic}\n", "\\?: malformed record"),
        (
            RECORD.format(id="sb-001").replace(
                "recipient: {name: Sanne, relation: collega}", "recipient: {name: Sanne}"
            ),
            "malformed record",
        ),
        ("id: sb-001\n", "expected a list of challenges"),
        ("", "expected a list of challenges"),
        (RECORD.format(id="sb-001") * 2, "sb-001: duplicate id"),
        (RECORD.format(id="sb-001").replace("lines: 8", "lines: 7"), "sb-001: 7 lines don't divide"),
    ],
)
def test_invalid_file_raises(tmp_path, text, problem):
    with pytest.raises(ChallengeError, match=problem):
        load_challenges(write(tmp_path, text))


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_challenges(tmp_path / "missing.yaml")


@pytest.mark.parametrize(
    "scheme, scoring",
    [("AABB", "AABB"), ("ABAB", "ABAB"), ("ABCB", "xBxB"), ("AAAA", "AAAA")],
)
def test_scoring_scheme_frees_unpaired_lines(scheme, scoring):
    assert replace(EXAMPLE, rhyme_scheme=scheme).scoring_scheme == scoring


def test_describe_scheme():
    assert (
        describe_scheme("AABB")
        == "In elk blok van 4 regels: regel 1 en 2 rijmen op elkaar; regel 3 en 4 rijmen op elkaar."
    )
    assert (
        describe_scheme("ABCB")
        == "In elk blok van 4 regels: regel 2 en 4 rijmen op elkaar; regel 1 en 3 hoeven niet te rijmen."
    )


def test_render_prompt_mentions_details_and_hides_gift_instruction():
    _, user = render_prompt(EXAMPLE)
    assert "Sanne, je collega" in user
    assert "- komt altijd te laat" in user
    assert "gebruik het woord 'wekker' nergens" in user
    assert "precies 8 regels, rijmschema AABB" in user


def test_describe_scheme_with_several_free_lines():
    assert describe_scheme("ABCC").endswith("regel 3 en 4 rijmen op elkaar; regel 1 en 2 hoeven niet te rijmen.")


def test_render_prompt_with_visible_gift_required_words_and_extra():
    challenge = replace(
        EXAMPLE,
        gift=Gift(item="een kookboek"),
        must_include=("Excel", "stroopwafel"),
        extra="Vertel het als een verhaal.",
    )
    system, user = render_prompt(challenge)
    assert system.startswith("Je bent een ervaren schrijver")
    assert "Het cadeau is: een kookboek. Verwerk het in het gedicht." in user
    assert "Gebruik deze woorden letterlijk: 'Excel', 'stroopwafel'." in user
    assert user.endswith("Vertel het als een verhaal.")
    assert "Acrostichon" not in user


def test_render_prompt_for_child_and_acrostic():
    child = replace(
        EXAMPLE, recipient=Recipient(name="Mila", relation="dochter", age=5), lines=4, acrostic="MILA", roast_level=0
    )
    _, user = render_prompt(child)
    assert "Mila, je dochter van 5 jaar" in user
    assert "het woord MILA" in user
