import pytest

from sintbench.judges import PanelResult, Score, Verdict
from sintbench.models import Model
from sintbench.rules import score_rules
from sintbench.scoring import WEIGHTS, final_score, judge_scale

POEM = "ik zag een kat\nik zag een rat\nik zag een boom\nik zag een stoom"


def panel(score: int) -> PanelResult:
    keys = ("creativity", "storyline", "humor", "daring", "personal", "fluency")
    verdict = Verdict(Model("j", "p"), {k: Score(score, "") for k in keys}, 1.0, 1, 1, False)
    return PanelResult(verdicts=(verdict,), failures={})


def test_judge_scale_maps_1_5_to_0_1():
    assert (judge_scale(1), judge_scale(3), judge_scale(5)) == (0, 0.5, 1)


def test_final_score_is_weighted_mean():
    rules = score_rules(POEM, "AABB")
    final = final_score(rules, panel(5))
    expected = 100 * (WEIGHTS["rhyme"] * rules.rhyme.score + WEIGHTS["length"] * rules.length.score + WEIGHTS["judges"])
    assert final.total == pytest.approx(expected / sum(WEIGHTS.values()))
    assert final.dimensions["humor"] == 1


def test_final_score_needs_judges():
    assert final_score(score_rules(POEM, "AABB"), PanelResult((), {"j": "down"})).total is None
