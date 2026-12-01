# Contributing

Contributions are welcome: a model you'd like to see, a harder challenge, a rhyme the checker gets wrong, or a fix.

## Setup

```sh
uv sync
uv run pre-commit install    # ruff, notebook output stripping, secret scan
uv run pytest --cov          # no API keys needed: tests never call a model
```

## Common contributions

- **A model:** add it to `benchmark/models.yaml`. Use `provider:name` for a direct call, and add a `price` if the model isn't served through a LiteLLM proxy.
- **A challenge:** add it to `benchmark/challenges.yaml` (fields in [docs/challenges.md](docs/challenges.md)) and check it with `uv run python scripts/dev/check_challenges.py`. Recipients must be fictional.
- **A rhyme the checker gets wrong:** add the pair to `data/labels/rhyme_pairs.csv` and run `uv run python scripts/dev/eval_rhyme.py`.

## Pull requests

- Keep a PR to one change, with tests for new code (CI requires 95% coverage).
- Ruff with Google-style docstrings. Comments explain *why*, not what; longer explanations go in `docs/`.
- Never commit API keys, `data/private/` or scraped poems; they are gitignored for a reason.
- The PR template asks what changes, why, and how you tested it.
