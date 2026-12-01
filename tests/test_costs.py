import json

import pytest

from sintbench.challenges import GENERATION_MAX_TOKENS, load_challenges
from sintbench.costs import (
    CHARS_PER_TOKEN,
    FALLBACK_PRICE,
    TOKENS_PER_MESSAGE,
    CostLine,
    estimate_run,
    estimate_tokens,
    gateway_prices,
    observed_output_tokens,
)
from sintbench.judges import ATTEMPTS, MAX_TOKENS
from sintbench.models import Lineup, Model, Price


def test_estimate_tokens_is_pessimistic():
    assert estimate_tokens("") == TOKENS_PER_MESSAGE
    assert estimate_tokens("x" * 250) == int(250 / CHARS_PER_TOKEN) + TOKENS_PER_MESSAGE
    # Measured: ~3.3 characters per token for our prompts, so the estimate must come out higher.
    assert estimate_tokens("x" * 3300) > 1000


def test_gateway_prices_per_million_and_skips_unknown():
    prices = gateway_prices(
        [
            {"model_name": "a", "model_info": {"input_cost_per_token": 3e-6, "output_cost_per_token": 15e-6}},
            {"model_name": "free", "model_info": {"input_cost_per_token": 0, "output_cost_per_token": 0}},
            {"model_name": "b", "model_info": {"input_cost_per_token": None}},
            {"model_name": "c", "model_info": None},
            {"model_name": "d"},
        ]
    )
    assert prices == {"a": Price(input=pytest.approx(3.0), output=pytest.approx(15.0)), "free": Price(0, 0)}


def write_completion(directory, name, model, completion_tokens):
    directory.mkdir(parents=True, exist_ok=True)
    data = {"model": model, "completion_tokens": completion_tokens}
    (directory / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


def test_observed_output_tokens_averages_per_model_over_caches(tmp_path):
    write_completion(tmp_path / "judge", "1", "a", 100)
    write_completion(tmp_path / "judge", "2", "a", 300)
    write_completion(tmp_path / "gen", "3", "b", 50)
    write_completion(tmp_path / "gen", "4", "b", None)
    write_completion(tmp_path / "gen", "5", "c", 0)
    assert observed_output_tokens([tmp_path / "judge", tmp_path / "gen"]) == {"a": 200, "b": 50}


def test_observed_output_tokens_with_no_caches():
    assert observed_output_tokens([]) == {}


def test_estimate_run_upper_bound_and_expectation():
    challenges = list(load_challenges())[:2]
    lineup = Lineup(
        contestants=(Model("gen", "x"),), judges=(Model("judge", "y"), Model("thinker", "z", max_tokens=12_000))
    )
    prices = {"gen": Price(1.0, 2.0)}
    gen, judge, thinker = estimate_run(lineup, challenges, prices, observed={"judge": 1000}, samples=3)

    assert (gen.role, gen.calls, gen.output_tokens_max) == ("contestant", 6, 6 * GENERATION_MAX_TOKENS)
    assert gen.price_known and gen.output_tokens_expected is None and gen.cost_expected is None
    assert gen.cost_max == pytest.approx(Price(1.0, 2.0).cost(gen.input_tokens, gen.output_tokens_max))

    assert (judge.role, judge.calls) == ("judge", 6 * ATTEMPTS)
    assert judge.output_tokens_max == 6 * ATTEMPTS * MAX_TOKENS
    assert judge.price == FALLBACK_PRICE and not judge.price_known
    assert judge.output_tokens_expected == 6 * 1000
    assert 0 < judge.cost_expected < judge.cost_max
    assert thinker.output_tokens_max == 6 * ATTEMPTS * 12_000


def test_estimate_run_prefers_price_from_lineup():
    challenges = list(load_challenges())[:1]
    own_price = Price(0.5, 0.5)
    lineup = Lineup(contestants=(Model("gen", "x", price=own_price),), judges=())
    [line] = estimate_run(lineup, challenges, {"gen": Price(9.0, 9.0)}, samples=1)
    assert line.price == own_price and line.price_known


def test_estimate_run_scales_with_samples_and_contestants():
    challenges = list(load_challenges())[:3]
    one = Lineup(contestants=(Model("a", "x"),), judges=(Model("j", "y"),))
    two = Lineup(contestants=(Model("a", "x"), Model("b", "z")), judges=(Model("j", "y"),))
    judge_one = estimate_run(one, challenges, {}, samples=1)[-1]
    judge_two = estimate_run(two, challenges, {}, samples=2)[-1]
    assert judge_two.calls == 4 * judge_one.calls


def test_cost_line_without_expectation():
    line = CostLine("m", "judge", 1, 100, 200, None, Price(1.0, 1.0), True)
    assert line.cost_expected is None
    assert line.cost_max == pytest.approx(300 / 1_000_000)
