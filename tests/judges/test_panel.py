import logging

import pytest
from support import verdict_json

from sintbench.judges import panel
from sintbench.judges.panel import (
    ATTEMPTS,
    MAX_TOKENS,
    JudgeError,
    PanelResult,
    PoemToJudge,
    default_panel,
    judge_poem,
    judge_poems,
)
from sintbench.llm import Completion
from sintbench.models import Model

POEM = PoemToJudge("Sinterklaas zat te denken,\nwat hij Sanne nu zou schenken.", roast_level=1)


class FakeComplete:
    """Replacement for `complete`: the next canned answer per model, or an error for unknown models."""

    def __init__(self, answers: dict[str, list[str]]):
        self.answers = answers
        self.calls = []

    def __call__(self, model, system, user, *, max_tokens=None, cache_dir=None, refresh=False):
        self.calls.append({"model": model, "max_tokens": max_tokens, "cache_dir": cache_dir, "refresh": refresh})
        if model not in self.answers:
            raise RuntimeError("model not available")
        return Completion(
            model=model,
            text=self.answers[model].pop(0),
            seconds=1.5,
            prompt_tokens=10,
            completion_tokens=5,
            cached=cache_dir is not None and not refresh,
        )


@pytest.fixture
def fake(monkeypatch):
    def install(answers):
        fake = FakeComplete(answers)
        monkeypatch.setattr(panel, "complete", fake)
        return fake

    return install


def test_default_panel_has_five_providers():
    judges = default_panel()
    assert len(judges) == len({j.provider for j in judges}) == 5


def test_judge_poem_returns_verdict_with_usage(fake, tmp_path):
    calls = fake({"m": [verdict_json(4)]})
    verdict = judge_poem(POEM, Model("m", "p"), cache_dir=tmp_path)
    assert verdict.judge == Model("m", "p")
    assert {s.score for s in verdict.scores.values()} == {4}
    assert (verdict.seconds, verdict.prompt_tokens, verdict.completion_tokens, verdict.cached) == (1.5, 10, 5, True)
    assert calls.calls == [{"model": "m", "max_tokens": MAX_TOKENS, "cache_dir": tmp_path, "refresh": False}]


def test_judge_poem_uses_the_judges_own_cap(fake):
    calls = fake({"m": [verdict_json(4)]})
    judge_poem(POEM, Model("m", "p", max_tokens=12_000))
    assert calls.calls[0]["max_tokens"] == 12_000


def test_judge_poem_retries_unusable_answer_bypassing_cache(fake, caplog):
    calls = fake({"m": ["sorry, I can't", verdict_json(2)]})
    with caplog.at_level(logging.WARNING):
        verdict = judge_poem(POEM, Model("m", "p"))
    assert verdict.scores["storyline"].score == 2
    assert [c["refresh"] for c in calls.calls] == [False, True]
    assert f"unusable verdict (attempt 1/{ATTEMPTS})" in caplog.text


def test_judge_poem_gives_up_after_attempts(fake):
    calls = fake({"m": ["nope"] * ATTEMPTS + ["never reached"]})
    with pytest.raises(JudgeError, match=f"m: no usable verdict after {ATTEMPTS} attempts"):
        judge_poem(POEM, Model("m", "p"))
    assert len(calls.calls) == ATTEMPTS


def test_judge_poem_lets_gateway_errors_through(fake):
    fake({})
    with pytest.raises(RuntimeError, match="model not available"):
        judge_poem(POEM, Model("m", "p"))


def test_panel_averages_and_records_failures(fake, caplog):
    fake({"a": [verdict_json(2)], "b": [verdict_json(4)]})
    judges = [Model("a", "x"), Model("b", "y"), Model("missing", "z")]
    with caplog.at_level(logging.ERROR):
        [result] = judge_poems([POEM], judges=judges)
    assert [v.judge.name for v in result.verdicts] == ["a", "b"]
    assert result.mean("humor") == 3
    assert result.means == dict.fromkeys(result.means, 3)
    assert result.overall == 3
    assert result.failures == {"missing": "model not available"}
    assert "missing: model not available" in caplog.text


def test_judges_skip_poems_from_their_own_family(fake):
    fake({"a": [verdict_json(2)], "b": [verdict_json(4), verdict_json(5)]})
    poems = [PoemToJudge("een", roast_level=2, author_provider="x"), PoemToJudge("twee", roast_level=2)]
    own_family, other = judge_poems(poems, judges=[Model("a", "x"), Model("b", "y")])
    assert [v.judge.name for v in own_family.verdicts] == ["b"]
    assert [v.judge.name for v in other.verdicts] == ["a", "b"]


def test_judge_poems_uses_default_panel(fake, monkeypatch):
    monkeypatch.setattr(panel, "default_panel", lambda: (Model("only", "p"),))
    fake({"only": [verdict_json(3)]})
    [result] = judge_poems([POEM])
    assert [v.judge.name for v in result.verdicts] == ["only"]


def test_judge_poems_without_poems():
    assert judge_poems([], judges=[Model("a", "x")]) == []


def test_panel_without_verdicts_has_no_scores():
    result = PanelResult(verdicts=(), failures={"a": "down"})
    assert result.mean("humor") is None
    assert result.overall is None
    assert set(result.means.values()) == {None}
