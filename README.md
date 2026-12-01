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

Scored 1–5 by a panel of five judge models, each from a different provider (`src/sintbench/judges.py`):

- Creativiteit: surprising images, jokes and rhymes
- Verhaallijn: one consistent storyline, no lines that exist only for the rhyme
- Humor: actually funny
- Durf: teasing that matches the requested roast level, without turning cruel
- Persoonlijk: uses the recipient's details meaningfully
- Natuurlijk Nederlands: no word order twisted to force a rhyme

Judge scores are checked against a small set of poems rated by hand.

Models are called through Gradient's LiteLLM gateway: a few frontier models and a broad set of open-weight models.

## Planned layout

```text
challenges/       challenge definitions
src/sintbench/    generation, rhyme detection, metrics, judges, reporting
data/labels/      hand-labelled rhyme pairs and human ratings
results/          generated poems and scores per run
docs/             benchmark design
```

## Development

Python, managed with [uv](https://docs.astral.sh/uv/); lint and format with ruff.

```sh
uv sync                              # installs everything, including a bundled espeak-ng (no system install)
uv run pytest                        # unit tests
uv run python scripts/eval_rhyme.py  # rhyme checker against the labelled pairs in data/labels/rhyme_pairs.csv
uv run python scripts/challenges.py  # validate challenges/challenges.yaml and show its distribution
uv run python scripts/challenges.py sb-001  # print the prompt a model gets for one challenge
```

Scripts log progress and errors to stderr (poems and reports go to stdout). Set `SINTBENCH_LOG_LEVEL=DEBUG` for more detail; `try_models.py --log-file results/try.log` also writes the log to a file.

The rhyme checker (`src/sintbench/rhyme.py`) converts line endings to phonemes with espeak-ng and compares them from the last stressed vowel, so a phrase can rhyme with a single word ("weet je / Margreetje").

Notebooks (clear their outputs before committing):

- `notebooks/inspect_poems.ipynb`: rule-based scores per poem and a line-by-line view.
- `notebooks/judge_poems.ipynb`: run the judge panel on one poem and compare the judges' scores and reasons. Reads the key from `secrets.env` itself; judge answers are cached in `results/cache/`.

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
   op run --env-file=secrets.env -- uv run python scripts/try_models.py --list
   op run --env-file=secrets.env -- uv run python scripts/try_models.py --challenge sb-001 --out results/try.json
   ```

## References

- POEMetric: The Last Stanza of Humanity, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695)
- CCiV: A Benchmark for Structure, Rhythm and Quality in LLM-Generated Chinese Ci Poetry, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081)
