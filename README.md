# SintBench

A benchmark for how well LLMs write Dutch Sinterklaas poems: short, rhyming, personal and a little bit mean.

> Status: planning. Nothing runs yet. See [docs/benchmark-design.md](docs/benchmark-design.md) for the full design.

## What it measures

Each model writes poems for about 50 challenges. A challenge describes a (fictional) recipient, a few of their habits and anecdotes, the gift, the rhyme scheme, the length and how hard the poem may tease.

Poems are scored in two groups, reported separately:

**Vorm (form), rule-based**

- Rhyme adherence: do line endings rhyme according to the instructed scheme (AABB, ABAB, ABCB, …)? Checked phonetically for Dutch.
- Form and constraints: line count, required words, gift mentioned (or deliberately not named), written in Dutch.
- Diversity: lexical diversity per poem, and whether a model keeps writing the same poem with the names swapped.

**Kwaliteit (quality), LLM judges**

Scored 1–5 by a panel of judge models from different providers:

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
```

The rhyme checker (`src/sintbench/rhyme.py`) converts line endings to phonemes with espeak-ng and compares them from the last stressed vowel, so a phrase can rhyme with a single word ("weet je / Margreetje").

## References

- POEMetric: The Last Stanza of Humanity, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695)
- CCiV: A Benchmark for Structure, Rhythm and Quality in LLM-Generated Chinese Ci Poetry, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081)
