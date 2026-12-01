import json
import logging

import pytest
from support import verdict_json

from sintbench.challenges import ROAST_LEVELS
from sintbench.judges.rubric import (
    DIMENSION_KEYS,
    DIMENSIONS,
    MAX_POEM_CHARS,
    SCORES,
    JudgeError,
    parse_verdict,
    system_prompt,
    user_prompt,
)

POEM = "Sinterklaas zat te denken,\nwat hij Sanne nu zou schenken."


def test_dimensions_have_an_anchor_for_every_score_and_unique_keys():
    assert len(DIMENSIONS) == 6
    assert len(set(DIMENSION_KEYS)) == len(DIMENSION_KEYS)
    assert all(set(d.anchors) == set(SCORES) for d in DIMENSIONS)


def test_system_prompt_contains_every_dimension_and_anchor():
    prompt = system_prompt()
    for d in DIMENSIONS:
        assert f"- {d.key} ({d.name}): {d.question}" in prompt
        assert all(anchor in prompt for anchor in d.anchors.values())


def test_user_prompt_with_assignment():
    prompt = user_prompt(POEM, roast_level=3, assignment="Schrijf een gedicht voor Sanne.")
    assert "## Assignment the poet was given\n\nSchrijf een gedicht voor Sanne." in prompt
    assert f"3 on a scale of 0-3: {ROAST_LEVELS[3]}" in prompt
    assert POEM in prompt
    shape = json.loads(prompt[prompt.index("{") :])
    assert list(shape) == list(DIMENSION_KEYS)


def test_user_prompt_without_assignment():
    prompt = user_prompt(POEM, roast_level=0)
    assert "No assignment is available" in prompt
    assert "Assignment the poet was given" not in prompt


def test_user_prompt_rejects_unknown_roast_level():
    with pytest.raises(KeyError):
        user_prompt(POEM, roast_level=7)


def test_long_poems_are_cut_for_judging(caplog):
    with caplog.at_level(logging.WARNING):
        prompt = user_prompt("x" * (MAX_POEM_CHARS + 500), roast_level=1)
    assert "x" * MAX_POEM_CHARS + "\n[...]" in prompt
    assert "x" * (MAX_POEM_CHARS + 1) not in prompt
    assert "cut to 4000" in caplog.text


def test_poem_at_the_limit_is_kept_whole():
    assert "[...]" not in user_prompt("x" * MAX_POEM_CHARS, roast_level=1)


def test_parse_verdict_tolerates_code_fences():
    scores = parse_verdict(f"Here you go:\n```json\n{verdict_json(5)}\n```")
    assert {s.score for s in scores.values()} == {5}
    assert scores["humor"].reason == "humor reason"


def test_parse_verdict_accepts_numeric_strings_and_missing_reason():
    data = {key: {"score": "2"} for key in DIMENSION_KEYS}
    scores = parse_verdict(json.dumps(data))
    assert scores["fluency"].score == 2 and scores["fluency"].reason == ""


@pytest.mark.parametrize(
    "text, problem",
    [
        ("no json here", "no JSON"),
        ("{not json}", "invalid JSON"),
        (json.dumps({"creativity": {"score": 3}}), "missing dimension"),
        (json.dumps({key: 3 for key in DIMENSION_KEYS}), "missing dimension"),
        (verdict_json(7), "outside 1-5"),
        (verdict_json(0), "outside 1-5"),
        (verdict_json().replace('"score": 4', '"score": "high"'), "no integer score"),
        (verdict_json().replace('"score": 4', '"score": null'), "no integer score"),
        (json.dumps({key: {"reason": "r"} for key in DIMENSION_KEYS}), "no integer score"),
    ],
)
def test_parse_verdict_rejects_bad_answers(text, problem):
    with pytest.raises(JudgeError, match=problem):
        parse_verdict(text)
