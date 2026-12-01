"""Cost estimate for a full run: an upper bound that can't be exceeded, and an expectation from observed usage.

The upper bound assumes every call uses its full output budget (`max_tokens`), every judge call is retried, and input
tokens are counted pessimistically from the prompt length. It holds as long as failed requests aren't billed and the
gateway's prices are right. Models without a known price get `FALLBACK_PRICE`, which is deliberately expensive.

The expectation replaces the output budgets with the mean output that each model actually used in earlier calls
(read from the completion caches), where there are any, and assumes no retries. It keeps the pessimistic input count,
which is a small share of the cost.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from sintbench.challenges import (
    GENERATION_MAX_TOKENS,
    SAMPLES_PER_CHALLENGE,
    Challenge,
    render_prompt,
)
from sintbench.judges import ATTEMPTS, MAX_POEM_CHARS, judge_max_tokens, system_prompt, user_prompt
from sintbench.models import Lineup, Model, Price

log = logging.getLogger(__name__)

CHARS_PER_TOKEN = 2.5
"""Pessimistic: our Dutch and English prompts measure 3.2-4 characters per token across providers."""
TOKENS_PER_MESSAGE = 20
"""Chat template overhead per call."""
FALLBACK_PRICE = Price(input=15.0, output=75.0)
"""Assumed for models without a known price; at the top of today's frontier prices, so the bound stays an upper one."""


def estimate_tokens(text: str) -> int:
    """Pessimistic token count for one message, chat template overhead included."""
    return int(len(text) / CHARS_PER_TOKEN) + TOKENS_PER_MESSAGE


def gateway_prices(model_info: Iterable[dict]) -> dict[str, Price]:
    """Prices from LiteLLM's `/model/info` entries; models it has no price for are left out."""
    prices = {}
    for entry in model_info:
        info = entry.get("model_info") or {}
        per_input, per_output = info.get("input_cost_per_token"), info.get("output_cost_per_token")
        if per_input is not None and per_output is not None:
            prices[entry["model_name"]] = Price(input=per_input * 1e6, output=per_output * 1e6)
    return prices


def observed_output_tokens(cache_dirs: Iterable[Path]) -> dict[str, float]:
    """Mean output tokens per model over the cached completions in `cache_dirs`."""
    tokens = defaultdict(list)
    for directory in cache_dirs:
        for path in directory.glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("completion_tokens"):
                tokens[data["model"]].append(data["completion_tokens"])
    return {model: mean(values) for model, values in tokens.items()}


@dataclass(frozen=True)
class CostLine:
    """Estimated tokens and cost of one model's calls in one role, for the whole run."""

    model: str
    role: str
    """"contestant" or "judge"."""
    calls: int
    input_tokens: int
    output_tokens_max: int
    output_tokens_expected: int | None
    """None when the model has no observed calls yet."""
    price: Price
    price_known: bool

    @property
    def cost_max(self) -> float:
        """Dollars if every call uses its full output budget."""
        return self.price.cost(self.input_tokens, self.output_tokens_max)

    @property
    def cost_expected(self) -> float | None:
        """Dollars at the observed mean output; None when the model has no observed calls yet."""
        if self.output_tokens_expected is None:
            return None
        return self.price.cost(self.input_tokens, self.output_tokens_expected)


def _price(model: Model, prices: dict[str, Price]) -> tuple[Price, bool]:
    if model.price:
        return model.price, True
    if model.name in prices:
        return prices[model.name], True
    return FALLBACK_PRICE, False


def estimate_run(
    lineup: Lineup,
    challenges: Sequence[Challenge],
    prices: dict[str, Price],
    observed: dict[str, float] | None = None,
    samples: int = SAMPLES_PER_CHALLENGE,
) -> list[CostLine]:
    """Cost lines for generating `samples` poems per challenge per contestant and judging every poem with every judge.

    Judges of the poem's own family are counted too, which only adds to the bound.
    """
    observed = observed or {}
    prompts = [render_prompt(c) for c in challenges]
    generation_input = samples * sum(estimate_tokens(s) + estimate_tokens(u) for s, u in prompts)
    generation_calls = samples * len(challenges)
    poems = generation_calls * len(lineup.contestants)

    longest_poem = "x" * MAX_POEM_CHARS
    judge_input_per_call = estimate_tokens(system_prompt()) + max(
        estimate_tokens(user_prompt(longest_poem, c.roast_level, render_prompt(c)[1])) for c in challenges
    )
    judge_calls = poems * ATTEMPTS

    lines = []
    for model in lineup.contestants:
        price, known = _price(model, prices)
        expected = observed.get(model.name)
        lines.append(
            CostLine(
                model=model.name,
                role="contestant",
                calls=generation_calls,
                input_tokens=generation_input,
                output_tokens_max=generation_calls * GENERATION_MAX_TOKENS,
                output_tokens_expected=round(generation_calls * expected) if expected else None,
                price=price,
                price_known=known,
            )
        )
    for model in lineup.judges:
        price, known = _price(model, prices)
        expected = observed.get(model.name)
        lines.append(
            CostLine(
                model=model.name,
                role="judge",
                calls=judge_calls,
                input_tokens=judge_calls * judge_input_per_call,
                output_tokens_max=judge_calls * judge_max_tokens(model),
                output_tokens_expected=round(poems * expected) if expected else None,
                price=price,
                price_known=known,
            )
        )
    return lines
