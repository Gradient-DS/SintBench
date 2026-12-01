"""Rebuild a run's scores.csv from its poems and verdicts, without calling a model.

Usage:
    uv run python scripts/bench/rescore.py 2026-12-01

For scoring changes after a run: the rules, the weights or how the panel is combined. A changed judge prompt needs
a new run.
"""

from __future__ import annotations

import argparse

from sintbench.challenges import load_challenges
from sintbench.log import setup_logging
from sintbench.paths import RUNS_DIR
from sintbench.run import leaderboard, rescore_run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_id", help="folder name under results/runs/")
    args = parser.parse_args()
    setup_logging()
    rows = rescore_run(RUNS_DIR / args.run_id, load_challenges())
    print("\n" + leaderboard(rows))


if __name__ == "__main__":
    main()
