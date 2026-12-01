import json

import pytest

from sintbench.judges import (
    DIMENSION_KEYS,
    MAX_POEM_CHARS,
    JudgeError,
    PoemToJudge,
    default_panel,
    judge_poem,
    judge_poems,
    panel,
    parse_verdict,
    system_prompt,
    user_prompt,
)
from sintbench.llm import Completion
from sintbench.models import Model

POEM = "Sinterklaas zat te denken,\nwat hij Sanne nu zou schenken."


def answer(score: int = 4) -> str:
    return json.dumps({key: {"reason": f"{key} reason", "score": score} for key in DIMENSION_KEYS})


def fake_complete(answers: dict[str, list[str]]):
    """Replacement for `complete` that returns the next canned answer per model, or raises for unknown models."""

    def complete(model, system, user, *, max_tokens=None, cache_dir=None, refresh=False):
        if model not in answers:
            raise RuntimeError("model not available")
        return Completion(model=model, text=answers[model].pop(0), seconds=1.0, prompt_tokens=10, completion_tokens=5)

    return complete


def test_parse_verdict_tolerates_code_fences():
    scores = parse_verdict(f"Here you go:\n```json\n{answer(5)}\n```")
    assert {s.score for s in scores.values()} == {5}
    assert scores["humor"].reason == "humor reason"


@pytest.mark.parametrize(
    "text, problem",
    [
        ("no json here", "no JSON"),
        ("{not json}", "invalid JSON"),
        (json.dumps({"creativity": {"score": 3}}), "missing dimension"),
        (answer(7), "outside 1-5"),
        (answer().replace('"score": 4', '"score": "high"'), "no integer score"),
    ],
)
def test_parse_verdict_rejects_bad_answers(text, problem):
    with pytest.raises(JudgeError, match=problem):
        parse_verdict(text)


def test_prompts_contain_rubric_poem_and_roast_level():
    assert all(key in system_prompt() for key in DIMENSION_KEYS)
    prompt = user_prompt(POEM, roast_level=3, assignment="Schrijf een gedicht voor Sanne.")
    assert POEM in prompt
    assert "Schrijf een gedicht voor Sanne." in prompt
    assert "3 on a scale of 0-3" in prompt
    assert "No assignment is available" in user_prompt(POEM, roast_level=1)


def test_long_poems_are_cut_for_judging():
    prompt = user_prompt("x" * (MAX_POEM_CHARS + 500), roast_level=1)
    assert "x" * MAX_POEM_CHARS + "\n[...]" in prompt
    assert "x" * (MAX_POEM_CHARS + 1) not in prompt


def test_default_panel_has_five_providers():
    assert len({j.provider for j in default_panel()}) == 5


def test_judge_poem_retries_unusable_answer(monkeypatch):
    monkeypatch.setattr(panel, "complete", fake_complete({"m": ["sorry, I can't", answer(2)]}))
    verdict = judge_poem(PoemToJudge(POEM, roast_level=1), Model("m", "p"))
    assert verdict.scores["storyline"].score == 2


def test_judge_poem_gives_up_after_attempts(monkeypatch):
    monkeypatch.setattr(panel, "complete", fake_complete({"m": ["nope", "still nope"]}))
    with pytest.raises(JudgeError, match="no usable verdict"):
        judge_poem(PoemToJudge(POEM, roast_level=1), Model("m", "p"))


def test_panel_averages_and_records_failures(monkeypatch):
    monkeypatch.setattr(panel, "complete", fake_complete({"a": [answer(2)], "b": [answer(4)]}))
    judges = [Model("a", "x"), Model("b", "y"), Model("missing", "z")]
    [result] = judge_poems([PoemToJudge(POEM, roast_level=2)], judges=judges)
    assert result.mean("humor") == 3
    assert result.overall == 3
    assert list(result.failures) == ["missing"]


def test_judges_skip_poems_from_their_own_family(monkeypatch):
    monkeypatch.setattr(panel, "complete", fake_complete({"a": [answer(2)], "b": [answer(4), answer(5)]}))
    poems = [PoemToJudge(POEM, roast_level=2, author_provider="x"), PoemToJudge(POEM, roast_level=2)]
    own_family, other = judge_poems(poems, judges=[Model("a", "x"), Model("b", "y")])
    assert [v.judge.name for v in own_family.verdicts] == ["b"]
    assert [v.judge.name for v in other.verdicts] == ["a", "b"]
