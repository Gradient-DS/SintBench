# Development

Where things are, how to test, and the tools for checking the benchmark itself.

## Layout

```text
benchmark/       what defines a run: challenges, models, human poem sources
src/sintbench/
  rules/         rule-based scores: rhyme, rhyme scheme, line length
  judges/        judge rubric, prompts, running the panel
  llm/           calling models: routing, answer cache, concurrency
  human/         human reference poems: fetching, parsing, filters, labels
  run.py         a full run: generate, judge, score, write results
  ...            challenges, models, scoring, costs, plots, paths
scripts/bench/   steps of a run (call models)
scripts/dev/     checks on the benchmark itself (offline, except the scraper)
notebooks/       inspect poems, scores and judge verdicts
data/labels/     hand-labelled rhyme pairs
results/runs/    results of full runs (gitignored for now)
tests/           mirrors src/sintbench/
```

`data/private/`, `secrets.env` and everything in `results/` except `results/runs/` are gitignored.

## Tests and checks

```sh
uv run pre-commit install    # ruff, notebook output stripping, secret scan on every commit
uv run pytest --cov          # tests; CI requires 95% coverage
```

No test calls a model API: model calls go through fakes in `tests/support.py`. CI runs the tests with coverage, plus security scans (secrets, Bandit, `pip-audit` on `uv.lock`) and the pre-commit hooks. Ruff follows a baseline: rules may be added, not removed.

## Checking the benchmark

```sh
uv run python scripts/dev/eval_rhyme.py              # rhyme checker against the labelled pairs
uv run python scripts/dev/check_challenges.py        # validate the challenges
uv run python scripts/dev/check_challenges.py sb-001 # print the prompt for one challenge
uv run python scripts/dev/score_poems.py FILE.json   # rhyme and length for a poem collection
```

The notebooks in `notebooks/` read `secrets.env` themselves. `try_bench.ipynb` shows the exact generation and judge prompts and runs the panel on one poem; `judge_poems.ipynb` compares two poems. Clear outputs before committing (the pre-commit hook strips them).
