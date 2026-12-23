# At Gradient

Setup that only applies inside Gradient. Everyone else can skip this.

## Gateway

The lineup in `benchmark/models.yaml` uses names from Gradient's LiteLLM gateway, which runs in the cluster. Forward it and leave it running:

```sh
kubectl port-forward -n ai-gateway svc/litellm-proxy 4000:4000
```

`LITELLM_BASE_URL` defaults to `http://localhost:4000/v1`, so nothing else is needed. The gateway also supplies prices for the cost estimate.

The Anthropic and OpenAI models (Fable as contestant, Sonnet 5.5 and Sol as judges) aren't on the gateway. They are called directly with provider keys, and their prices are set in `models.yaml`.

Known issue: the gateway serves Gemma 4 without a reasoning parser, so its thinking ends up in the answer text, with no marker to strip it by. Gemma is out of the lineup until that's fixed.

## Keys

Use 1Password references in `secrets.env` instead of keys (the vault and item are in the team's 1Password); they're resolved with the `op` CLI when a script starts:

```sh
LITELLM_KEY="op://<vault>/<item>/<field>"
ANTHROPIC_API_KEY="op://<vault>/<item>/<field>"
OPENAI_API_KEY="op://<vault>/<item>/<field>"
MISTRAL_API_KEY="op://<vault>/<item>/<field>"
```

If 1Password is locked, `op` times out with "authorization timeout": unlock it and run again.

## CI

`.github/workflows/security.yml` and the pre-commit check use reusable workflows from `Gradient-DS/ci-workflows`: gitleaks, Bandit, `pip-audit` and pre-commit, with `gate` as the single required check on `main`. The pre-commit workflow also checks the ruff config against the org baseline (`pre-commit/ruff-baseline.toml` in that repo): the rule families E, F, W, I, UP, B, SIM and D, and Google-style docstrings.

The coverage badge only renders once the repository is public.
