import pytest

from sintbench.judges import PanelResult, Score, Verdict
from sintbench.models import Model
from sintbench.rules import score_rules
from sintbench.scoring import WEIGHTS, centred_mean, final_score, judge_offsets, judge_scale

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


def panel_of(scores: dict[str, int]) -> PanelResult:
    keys = ("creativity", "storyline", "humor", "daring", "personal", "fluency")
    verdicts = tuple(Verdict(Model(j, j), {k: Score(s, "") for k in keys}, 1.0, 1, 1, False) for j, s in scores.items())
    return PanelResult(verdicts=verdicts, failures={})


def test_judge_offsets_make_a_poem_score_the_same_whoever_sat_out():
    # "harsh" always scores 2 below "mild"; the two poems are equally good, but harsh sat out the second.
    full, without_harsh = panel_of({"harsh": 2, "mild": 4, "other": 3}), panel_of({"mild": 4, "other": 3})
    offsets = judge_offsets([full, without_harsh, panel_of({"harsh": 1, "mild": 3, "other": 2})])

    assert offsets["harsh"]["humor"] == pytest.approx(-1)
    assert offsets["mild"]["humor"] == pytest.approx(1)
    assert full.mean("humor") != without_harsh.mean("humor")
    assert centred_mean(full, "humor", offsets) == pytest.approx(centred_mean(without_harsh, "humor", offsets))


def test_final_score_reports_centred_and_raw_judges():
    rules = score_rules(POEM, "AABB")
    offsets = {"j": dict.fromkeys(("creativity", "storyline", "humor", "daring", "personal", "fluency"), 1.0)}
    final = final_score(rules, panel(4), offsets)
    assert final.judges == pytest.approx(0.5) and final.judges_raw == pytest.approx(0.75)
    assert final_score(rules, panel(5), {"j": {"humor": -2.0}}).dimensions["humor"] == 1  # clamped to the scale


def test_judge_offsets_without_verdicts():
    assert judge_offsets([PanelResult((), {})]) == {}
