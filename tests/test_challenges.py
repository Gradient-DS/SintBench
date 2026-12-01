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
    ],
)
def test_validate_catches_problems(change, problem):
    assert validate(EXAMPLE) == []
    problems = validate(replace(EXAMPLE, **change))
    assert any(problem in p for p in problems), problems


def test_invalid_file_raises(tmp_path):
    path = tmp_path / "challenges.yaml"
    path.write_text("- {id: sb-001, category: classic}\n")
    with pytest.raises(ChallengeError):
        load_challenges(path)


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


def test_render_prompt_for_child_and_acrostic():
    child = replace(
        EXAMPLE, recipient=Recipient(name="Mila", relation="dochter", age=5), lines=4, acrostic="MILA", roast_level=0
    )
    _, user = render_prompt(child)
    assert "Mila, je dochter van 5 jaar" in user
    assert "het woord MILA" in user
