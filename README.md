# SintBench

A benchmark for how well LLMs write Dutch Sinterklaas poems: short, rhyming, personal and a little bit mean.

> Status: early. The rhyme checker, scheme scoring, a first draft of the 50 challenges, a model-calling script and the judge panel work; the full generation and judging pipeline doesn't exist yet. See [docs/benchmark-design.md](docs/benchmark-design.md) for the full design.

## What it measures

Each model writes poems for about 50 challenges. A challenge describes a (fictional) recipient, a few of their habits and anecdotes, the gift, the rhyme scheme, the length and how hard the poem may tease.

Poems are scored in two groups, reported separately:

**Vorm (form), rule-based**

- Rhyme adherence: do line endings rhyme according to the instructed scheme (AABB, ABAB, ABCB, …)? Checked phonetically for Dutch.
- Form and constraints: line count, required words, gift mentioned (or deliberately not named), written in Dutch.
- Diversity: lexical diversity per poem, and whether a model keeps writing the same poem with the names swapped.

**Kwaliteit (quality), LLM judges**

Scored 1–5 by a panel of five judge models, each from a different provider (`src/sintbench/judges/`):

- Creativiteit: surprising images, jokes and rhymes
- Verhaallijn: one consistent storyline, no lines that exist only for the rhyme
- Humor: actually funny
- Durf: teasing that matches the requested roast level, without turning cruel
- Persoonlijk: uses the recipient's details meaningfully
- Natuurlijk Nederlands: no word order twisted to force a rhyme

Judge scores are checked against a small set of poems rated by hand.

**Final score**: one number from 0 to 100 per poem, a weighted mean of rhyme (30%), length balance (10%) and the judges' overall mean (60%, mapped from 1–5). The two groups stay visible next to it. See `src/sintbench/scoring.py`.

Models are called through Gradient's LiteLLM gateway: a few frontier models and a broad set of open-weight models.

## Layout

```text
benchmark/            what defines a run: challenges.yaml (50 challenges), models.yaml (contestants, judges)
src/sintbench/
  rules/              rule-based scores ("Vorm"): rhyme, rhyme scheme, line-length balance
  judges/             LLM judges ("Kwaliteit"): rubric and prompts, running the panel
  llm/                calling models through the LiteLLM gateway: client, cache, concurrency, env files
  challenges.py       challenge model and the prompt a model gets
  models.py           the model lineup and prices
  scoring.py          the final score per poem
  costs.py            cost estimate for a run
  plots.py            charts for the notebooks
  paths.py            where everything lives in the repo
scripts/
  bench/              steps of a run (need the gateway): try_models, estimate_cost
  dev/                tools to develop and check the benchmark (offline): eval_rhyme, check_challenges, score_poems
data/labels/          hand-labelled rhyme pairs (and later human ratings)
data/private/         gitignored: real poems with real names
notebooks/            inspection notebooks (clear outputs before committing)
results/              gitignored: generated poems, scores, cached model answers
docs/                 benchmark design
tests/                one test file per module
```

## Development

Python, managed with [uv](https://docs.astral.sh/uv/); lint and format with ruff.

```sh
uv sync                              # installs everything, including a bundled espeak-ng (no system install)
uv run pytest                        # unit tests
uv run python scripts/dev/eval_rhyme.py        # rhyme checker against the labelled pairs in data/labels/
uv run python scripts/dev/check_challenges.py  # validate benchmark/challenges.yaml, show its distribution
uv run python scripts/dev/check_challenges.py sb-001  # print the prompt a model gets for one challenge
```

Scripts log progress and errors to stderr (poems and reports go to stdout). Set `SINTBENCH_LOG_LEVEL=DEBUG` for more detail; `scripts/bench/try_models.py --log-file results/try.log` also writes the log to a file.

The rhyme checker (`src/sintbench/rules/rhyme.py`) converts line endings to phonemes with espeak-ng and compares them from the last stressed vowel, so a phrase can rhyme with a single word ("weet je / Margreetje").

Notebooks (clear their outputs before committing):

- `notebooks/inspect_poems.ipynb`: rule-based scores per poem and a line-by-line view.
- `notebooks/judge_poems.ipynb`: compare one of your own poems with a generated one: rhyme map, judge scores and reasons, charts. Reads the key from `secrets.env` itself; judge answers are cached in `results/cache/`.

### Calling models

Models are called through the LiteLLM gateway, which runs inside the cluster. Locally:

1. Forward the gateway: `kubectl port-forward -n ai-gateway svc/litellm-proxy 4000:4000` (leave it running).
2. Create `secrets.env` (gitignored) with a 1Password secret reference to your LiteLLM key, not the key itself:

   ```sh
   LITELLM_KEY=op://<vault>/<item>/<field>
   LITELLM_BASE_URL=http://localhost:4000/v1
   ```

3. Run scripts through the 1Password CLI, which fills in the key:

   ```sh
   op run --env-file=secrets.env -- uv run python scripts/bench/try_models.py --list
   op run --env-file=secrets.env -- uv run python scripts/bench/try_models.py --challenge sb-001 --out results/try.json
   op run --env-file=secrets.env -- uv run python scripts/bench/estimate_cost.py
   ```

The models for a run (contestants and judges) are listed in `benchmark/models.yaml`. Calls run concurrently, at most 20 requests in flight (`SINTBENCH_MAX_CONCURRENCY`), and every call has an output token cap, so a run has a hard cost ceiling. `scripts/bench/estimate_cost.py` prints that ceiling for a full run, using the gateway's prices, plus an expected cost based on the tokens the models used so far.

## References

- POEMetric: The Last Stanza of Humanity, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695)
- CCiV: A Benchmark for Structure, Rhythm and Quality in LLM-Generated Chinese Ci Poetry, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081)
