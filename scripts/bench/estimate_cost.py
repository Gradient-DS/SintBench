"""Estimate the cost of a full run: an upper bound, and an expectation from the token usage seen so far.

Usage:
    uv run python scripts/bench/estimate_cost.py [--samples 3]

Prices come from `price` in benchmark/models.yaml, else from the LiteLLM proxy; models with neither get the
(expensive) fallback price.
Observed usage is read from the completion caches under results/cache/.
"""

from __future__ import annotations

import argparse
import logging

from sintbench.challenges import SAMPLES_PER_CHALLENGE, load_challenges
from sintbench.costs import FALLBACK_PRICE, estimate_run, gateway_prices, observed_output_tokens
from sintbench.llm import load_secrets, model_info
from sintbench.log import setup_logging
from sintbench.models import load_lineup
from sintbench.paths import CACHE_DIR

log = logging.getLogger("estimate_cost")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--samples", type=int, default=SAMPLES_PER_CHALLENGE, help="poems per challenge per model")
    args = parser.parse_args()
    setup_logging()
    load_secrets()

    try:
        prices = gateway_prices(model_info())
    except Exception as error:
        log.error("no prices from the gateway (%s); using the fallback price for every model", error)
        prices = {}
    observed = observed_output_tokens(d for d in CACHE_DIR.glob("*") if d.is_dir())
    lines = estimate_run(load_lineup(), load_challenges(), prices, observed, samples=args.samples)

    header = f"{'model':<48}{'role':<12}{'calls':>7}{'in (M)':>9}{'out max (M)':>13}{'$/M in/out':>15}"
    header += f"{'max $':>10}{'expected $':>12}"
    print(header)
    for line in lines:
        price = f"{line.price.input:.2f}/{line.price.output:.2f}" + ("" if line.price_known else "*")
        expected = f"{line.cost_expected:,.2f}" if line.cost_expected is not None else "-"
        print(
            f"{line.model:<48}{line.role:<12}{line.calls:>7}{line.input_tokens / 1e6:>9.2f}"
            f"{line.output_tokens_max / 1e6:>13.2f}{price:>15}{line.cost_max:>10,.2f}{expected:>12}"
        )

    for role in ("contestant", "judge"):
        print(f"\n{role}s: upper bound ${sum(x.cost_max for x in lines if x.role == role):,.0f}", end="")
    total_max = sum(x.cost_max for x in lines)
    known_expected = [x for x in lines if x.cost_expected is not None]
    print(f"\n\nupper bound, full run: ${total_max:,.0f}")
    if known_expected:
        print(
            f"expected for the {len(known_expected)} lines with observed usage: "
            f"${sum(x.cost_expected for x in known_expected):,.0f} "
            f"(upper bound for the same lines ${sum(x.cost_max for x in known_expected):,.0f})"
        )
    if any(not x.price_known for x in lines):
        print(f"* no price on the gateway: assumed ${FALLBACK_PRICE.input:.0f}/${FALLBACK_PRICE.output:.0f} per M")


if __name__ == "__main__":
    main()
