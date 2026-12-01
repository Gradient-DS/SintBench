<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/sintbench-logo-dark.svg">
  <img src="assets/sintbench-logo-light.svg" alt="SintBench" width="420">
</picture>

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
  llm/           calling models (LiteLLM proxy or provider APIs): routes, cache, concurrency
  human/         human reference poems from the web: fetching (cached, Wayback), parsing, filters
  ...            challenges, models, scoring, costs, plots, paths
scripts/bench/   steps of a run (call models)
scripts/dev/     tools to check the benchmark itself (offline, except scrape_human_poems)
notebooks/       inspect poems, scores and judge verdicts
data/labels/     hand-labelled rhyme pairs
tests/           mirrors src/sintbench/
assets/          logos (light and dark, SVG and PNG)
results/runs/    results of full runs: poems, judge verdicts with reasons, scores
```

`data/private/`, `secrets.env` and everything in `results/` except `results/runs/` are gitignored.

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

Every route speaks the OpenAI chat API. A model name with a provider prefix is called at that provider with your own key: `anthropic:claude-opus-5-5`, `openai:gpt-6.2-sol`, `mistral:mistral-large-latest`, `google:gemini-2.5-pro`. A name without a prefix goes to a [LiteLLM](https://docs.litellm.ai/) proxy. You only need keys for the routes you use.

1. Copy `secrets.env.example` to `secrets.env` (gitignored) and fill in your keys. Values can also be 1Password references (`op://vault/item/field`); they are resolved with the `op` CLI.
2. Pick the models in `benchmark/models.yaml`. The lineup uses names from Gradient's gateway; without it, give each model its `provider:` prefix, or point `LITELLM_BASE_URL` at your own LiteLLM proxy.
3. Run:

   ```sh
   uv run python scripts/bench/try_models.py --list                    # the models your keys can reach
   uv run python scripts/bench/try_models.py --challenge sb-001 --out results/try.json
   uv run python scripts/bench/estimate_cost.py                        # upper bound for a full run
   uv run python scripts/bench/run.py --limit 3 --run-id pilot         # a pilot on 3 challenges
   uv run python scripts/bench/run.py                                  # the full run
   ```

A run writes `poems.jsonl`, `verdicts.jsonl`, `scores.csv` and `run.json` to `results/runs/<run id>/`; if it fails halfway, run it again. Scripts and notebooks read `secrets.env` themselves; variables already set in the environment win. Calls run concurrently (at most 20 at a time, `SINTBENCH_MAX_CONCURRENCY`), answers are cached in `results/cache/`, and every call has an output token cap, so `estimate_cost.py` can give a hard upper bound. Prices come from the LiteLLM proxy; give other models a `price` in `benchmark/models.yaml`.

**At Gradient:** the gateway runs in the cluster. Forward it with `kubectl port-forward -n ai-gateway svc/litellm-proxy 4000:4000` and use the 1Password references for `secrets.env`.

## References

- POEMetric: The Last Stanza of Humanity, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695)
- CCiV: A Benchmark for Structure, Rhythm and Quality in LLM-Generated Chinese Ci Poetry, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081)
