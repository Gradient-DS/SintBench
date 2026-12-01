import pytest

from sintbench.challenges import GENERATION_MAX_TOKENS, load_challenges
from sintbench.costs import FALLBACK_PRICE, estimate_run, estimate_tokens, gateway_prices
from sintbench.judges import ATTEMPTS, MAX_TOKENS
from sintbench.models import Lineup, Model, Price


def test_gateway_prices_per_million_and_skips_unknown():
    prices = gateway_prices(
        [
            {"model_name": "a", "model_info": {"input_cost_per_token": 3e-6, "output_cost_per_token": 15e-6}},
            {"model_name": "b", "model_info": {"input_cost_per_token": None}},
            {"model_name": "c"},
        ]
    )
    assert prices == {"a": Price(input=pytest.approx(3.0), output=pytest.approx(15.0))}


def test_estimate_run_upper_bound():
    challenges = list(load_challenges())[:2]
    lineup = Lineup(contestants=(Model("gen", "x"),), judges=(Model("judge", "y"),))
    lines = estimate_run(lineup, challenges, {"gen": Price(1.0, 2.0)}, observed={"judge": 1000}, samples=3)
    gen, judge = lines
    assert gen.calls == 6 and gen.output_tokens_max == 6 * GENERATION_MAX_TOKENS
    assert gen.price_known and gen.output_tokens_expected is None
    assert judge.calls == 6 * ATTEMPTS and judge.output_tokens_max == 6 * ATTEMPTS * MAX_TOKENS
    assert judge.price == FALLBACK_PRICE and not judge.price_known
    assert judge.output_tokens_expected == 6 * 1000
    assert judge.cost_expected < judge.cost_max


def test_estimate_tokens_is_pessimistic():
    # Measured: ~3.3 characters per token for our prompts.
    assert estimate_tokens("x" * 3300) > 1000
