# SintBench

[![tests](https://github.com/Gradient-DS/SintBench/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Gradient-DS/SintBench/actions/workflows/tests.yml)
[![security](https://github.com/Gradient-DS/SintBench/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/Gradient-DS/SintBench/actions/workflows/security.yml)
[![coverage](https://raw.githubusercontent.com/Gradient-DS/SintBench/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/Gradient-DS/SintBench/blob/python-coverage-comment-action-data/htmlcov/index.html)

A benchmark for how well LLMs write Dutch Sinterklaas poems: short, rhyming, personal and a little bit mean.

> Status: early. The rhyme checker, the 50 challenges, the judge panel and the final score work; the full generation and judging pipeline is next. The design is in [docs/benchmark-design.md](docs/benchmark-design.md).

## What it measures

Each model writes poems for 50 challenges. A challenge describes a fictional recipient, a few of their habits, the gift, the rhyme scheme, the length and how hard the poem may tease.

- **Vorm** (rule-based): do the lines rhyme according to the instructed scheme (AABB, ABAB, ABCB, AAAA), checked phonetically for Dutch, and are rhyming lines about equally long?
- **Kwaliteit** (LLM judges): five judge models from different providers score creativity, storyline, humor, daring, personalization and natural Dutch from 1 to 5.
- **Final score**: 0–100 per poem, 30% rhyme, 10% length balance and 60% judges.

## Layout

```text
benchmark/       what defines a run: challenges.yaml, models.yaml (contestants, judges),
                 human_sources.yaml (where the human reference poems come from; no poem text)
src/sintbench/
  rules/         rule-based scores: rhyme, rhyme scheme, line length
  judges/        LLM judges: rubric, prompts, running the panel
  llm/           calling models through the LiteLLM gateway: client, cache, concurrency
  human/         human reference poems from the web: fetching (cached, Wayback), parsing, filters
  ...            challenges, models, scoring, costs, plots, paths
scripts/bench/   steps of a run (need the gateway)
scripts/dev/     tools to check the benchmark itself (offline, except scrape_human_poems)
notebooks/       inspect poems, scores and judge verdicts
data/labels/     hand-labelled rhyme pairs
tests/           mirrors src/sintbench/
```

`data/private/`, `results/` and `secrets.env` are gitignored.

## Development

Python 3.12 with [uv](https://docs.astral.sh/uv/). espeak-ng comes bundled with a Python package, so there is nothing to install system-wide.

```sh
uv sync                          # install
uv run pre-commit install        # ruff, notebook output stripping, secret scan on every commit
uv run pytest --cov              # tests with coverage

uv run python scripts/dev/eval_rhyme.py              # rhyme checker against the labelled pairs
uv run python scripts/dev/check_challenges.py        # validate the challenges
uv run python scripts/dev/check_challenges.py sb-001 # show the prompt for one challenge
uv run python scripts/dev/scrape_human_poems.py      # human reference poems -> data/private/human_poems.json
uv run python scripts/dev/score_poems.py data/private/human_poems.json  # their rhyme and length scores
```

The human reference set holds real Sinterklaas poems from the web, dated before 2022-12-01 so they predate ChatGPT. They are copyrighted, so they stay in `data/private/`: only the scraper and the source list are committed. See [docs/benchmark-design.md](docs/benchmark-design.md) §5.1.

CI runs the tests with coverage (at least 95%), and the org's security scans: gitleaks, Bandit, pip-audit on `uv.lock` and the pre-commit hooks.

## Calling models

Models are called through Gradient's LiteLLM gateway, which runs inside the cluster.

1. Forward it and leave it running: `kubectl port-forward -n ai-gateway svc/litellm-proxy 4000:4000`
2. Create `secrets.env` with a 1Password reference, not the key itself:

   ```sh
   LITELLM_KEY=op://<vault>/<item>/<field>
   LITELLM_BASE_URL=http://localhost:4000/v1
   ```

3. Run through the 1Password CLI:

   ```sh
   op run --env-file=secrets.env -- uv run python scripts/bench/try_models.py --challenge sb-001 --out results/try.json
   op run --env-file=secrets.env -- uv run python scripts/bench/estimate_cost.py
   ```

Calls run concurrently (at most 20 at a time), answers are cached in `results/cache/`, and every call has an output token cap, so `estimate_cost.py` can give a hard upper bound for a full run. Notebooks read `secrets.env` themselves.

## References

- POEMetric: The Last Stanza of Humanity, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695)
- CCiV: A Benchmark for Structure, Rhythm and Quality in LLM-Generated Chinese Ci Poetry, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081)
