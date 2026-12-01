"""A full benchmark run: generate, judge and score, then write the results to results/runs/<run id>/.

Usage:
    uv run python scripts/bench/run.py                       # everything, run id = today's date
    uv run python scripts/bench/run.py --limit 3 --run-id pilot   # the first 3 challenges, to check before spending
    uv run python scripts/bench/run.py --challenges sb-001 sb-002 --log-file results/run.log

Safe to run again after a failure: every answer is cached, so only missing calls are made. Check the cost first with
scripts/bench/estimate_cost.py.
"""

from __future__ import annotations

import argparse
import csv
import logging
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from sintbench.challenges import SAMPLES_PER_CHALLENGE, load_challenges
from sintbench.llm import load_secrets
from sintbench.log import setup_logging
from sintbench.models import load_lineup
from sintbench.paths import RUNS_DIR
from sintbench.run import generate_poems, judge_run, write_run

log = logging.getLogger("run")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id", default=date.today().isoformat(), help="output folder name under results/runs/")
    parser.add_argument("--challenges", nargs="+", help="challenge ids (default: all)")
    parser.add_argument("--limit", type=int, help="only the first N challenges")
    parser.add_argument("--samples", type=int, default=SAMPLES_PER_CHALLENGE, help="poems per challenge per model")
    parser.add_argument("--log-file", type=Path, help="also write logs to this file")
    args = parser.parse_args()
    setup_logging(log_file=args.log_file)
    load_secrets()

    challenge_set = load_challenges()
    challenges = [challenge_set[c] for c in args.challenges] if args.challenges else list(challenge_set)
    challenges = challenges[: args.limit] if args.limit else challenges
    lineup = load_lineup()
    out_dir = RUNS_DIR / args.run_id
    log.info(
        "run %s: %d challenges x %d contestants x %d samples, %d judges",
        args.run_id,
        len(challenges),
        len(lineup.contestants),
        args.samples,
        len(lineup.judges),
    )

    poems, failures = generate_poems(lineup, challenges, samples=args.samples)
    panels = judge_run(poems, lineup.judges)
    write_run(out_dir, poems, panels, lineup, failures, args.samples)

    totals = defaultdict(list)
    with (out_dir / "scores.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["total"]:
                totals[row["model"]].append(float(row["total"]))
    print(f"\n{'model':<48}{'poems':>6}{'mean total':>12}")
    for model, values in sorted(totals.items(), key=lambda kv: -mean(kv[1])):
        print(f"{model:<48}{len(values):>6}{mean(values):>12.1f}")
    if failures:
        print(f"\n{len(failures)} poems failed to generate; see run.json. Run again to retry them.")


if __name__ == "__main__":
    main()
