<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/sintbench-logo-dark.svg">
  <img src="assets/sintbench-logo-light.svg" alt="SintBench" width="420">
</picture>

[![tests](https://github.com/Gradient-DS/SintBench/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Gradient-DS/SintBench/actions/workflows/tests.yml)
[![security](https://github.com/Gradient-DS/SintBench/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/Gradient-DS/SintBench/actions/workflows/security.yml)
[![coverage](https://raw.githubusercontent.com/Gradient-DS/SintBench/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/Gradient-DS/SintBench/blob/python-coverage-comment-action-data/htmlcov/index.html)

</div>

SintBench measures how well LLMs write Dutch Sinterklaas poems.

**Sinterklaas?**

Sinterklaas is the version Santa Claus grew out of. Every year on the 5th of December, Dutch families swap presents to celebrate. These presents often come with a poem "from Sinterklaas".
For some reason, LLM's struggle with writing these poems a lot. In this benchmark, we test a variety of models to see how well they write Sinterklaas poems.

## What it measures

Every model writes a poem for each of 50 challenges: a fictional recipient, a few of their habits, a gift, a rhyme scheme, a length and how hard to tease. Each poem gets:

- **Rhyme and form**, checked by rules. Do the lines rhyme as instructed (phonetically, for Dutch), and are rhyming lines (almost) equally long?
- **Quality**, from a panel of five LLM judges from different providers: creativity, storyline, humor, daring, personalization and natural Dutch, 1 to 5.
- **A final score** from 0 to 100: 30% rhyme, 10% length balance, 60% judges./m

## Run the bench

You need:

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 and everything else; espeak-ng for the rhyme check comes bundled.
- An API key for at least one provider: Anthropic, OpenAI, Mistral or Google, or a [LiteLLM](https://docs.litellm.ai/) proxy in front of any other models. The default lineup assumes a LiteLLM proxy; without one, prefix each model in `benchmark/models.yaml` with its provider.

```sh
uv sync
cp secrets.env.example secrets.env                            # add API keys for the providers you use
uv run python scripts/bench/estimate_cost.py                  # upper bound for a full run
uv run python scripts/bench/run.py --limit 3 --run-id pilot   # a pilot on 3 challenges
uv run python scripts/bench/run.py                            # the full run
```

A model name like `anthropic:claude-opus-5-5` calls that provider directly (`anthropic`, `openai`, `mistral`, `google`); other names go to the LiteLLM proxy. Results land in `results/runs/<run id>/`. An interrupted run picks up where it stopped when you start it again.

More in [docs/](docs/README.md). Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Code: [MIT](LICENSE). Challenges, rhyme labels and run results: [CC BY 4.0](LICENSE-DATA).
