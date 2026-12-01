# Running the bench

How models are called, what it costs, and what a run writes.

## Models and keys

The lineup is `benchmark/models.yaml`: contestants, which write poems, and judges, which score them. Every route speaks the OpenAI chat API, so one client serves them all:

- `provider:name` is called at that provider with your own key: `anthropic`, `openai`, `mistral` or `google`. The separator is a colon because proxy names already contain slashes (`openai/gpt-oss-120b`).
- Any other name goes to a [LiteLLM](https://docs.litellm.ai/) proxy at `LITELLM_BASE_URL` (default `http://localhost:4000/v1`). Fallbacks are disabled, so the proxy can't answer with another model.

Keys go in `secrets.env` (copy `secrets.env.example`): `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `GEMINI_API_KEY`, `LITELLM_KEY`. You only need the ones for the routes you use. Scripts and notebooks read the file themselves, and variables already set in the environment win. Values may be 1Password references (`op://vault/item/field`), resolved with the `op` CLI.

Adding a provider with an OpenAI-compatible endpoint takes one entry in `PROVIDERS` (`src/sintbench/llm/providers.py`).

## Caching and resuming

Every answer is cached on disk in `results/cache/`, keyed by model, prompts and output cap. If a run stops halfway, start it again: finished calls come from the cache, and only the missing ones are made. Empty or failed answers aren't cached. A changed prompt means a new key, so a stale answer is never reused.

Calls run on threads, at most 20 at a time across the whole process (`SINTBENCH_MAX_CONCURRENCY`). Threads rather than asyncio, so the same code works in scripts and in Jupyter.

## Output caps and cost

Every call has an output cap, reasoning included: 16k tokens for a poem, 4k for a verdict. Judges that reason at length get their own cap in `models.yaml` (`max_tokens`). The caps make the cost bounded:

```sh
uv run python scripts/bench/estimate_cost.py
```

- **Upper bound:** every call uses its full cap, every judge call takes all three attempts, and input is counted pessimistically. It can't be exceeded as long as failed requests aren't billed.
- **Expected:** the mean output each model actually used in earlier calls, read from the cache.

Prices come from `price` in `models.yaml`, else from the proxy's model info. Directly called models need a `price`. A model without one gets a fallback of $15/$75 per million tokens, deliberately high so it can't break the bound. Judging dominates the cost: five judges score every poem.

## Run output

`scripts/bench/run.py` generates, judges and scores, then writes `results/runs/<run id>/`. This folder is committed; the rest of `results/` is not.

| File | Contents |
| --- | --- |
| `poems.jsonl` | one poem per line: challenge, model, text, token usage; `raw_text` when leaked reasoning or code fences were removed |
| `verdicts.jsonl` | one judge verdict per line: a score and a reason per dimension |
| `scores.csv` | one row per poem asked for: status, final score, rhyme, length balance, panel means, lines written vs asked |
| `run.json` | settings, lineup, judge prompt version, judge offsets, and the poems or verdicts that failed |

After a change to the scoring, `uv run python scripts/bench/rescore.py <run id>` rebuilds `scores.csv` from the poems and verdicts without calling a model.

Use `--limit N` or `--challenges sb-001 sb-002` for a pilot. `scripts/bench/try_models.py` sends one challenge to a few models and prints the poems, which is handy for a quick look.
