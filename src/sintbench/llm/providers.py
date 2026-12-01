"""Where a model is called: Gradient's LiteLLM gateway, or a provider's own API with your own key.

A model name with a provider prefix goes straight to that provider: `anthropic:claude-opus-5-5`,
`openai:gpt-6.2-astra`. Any other name goes to the gateway, as the gateway names it (`gemini-2.5-pro`,
`zai-org/GLM-5.3`). The prefix uses a colon because gateway names already contain slashes (`openai/gpt-oss-120b`).

Every route speaks the OpenAI chat completions API, so one client type serves all of them. Keys come from the
environment, under each provider's usual variable name; a route without its key fails only when it is used.
Adding a provider with an OpenAI-compatible endpoint is one entry in `PROVIDERS`.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache

from openai import OpenAI

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 300
"""Reasoning models can take minutes for a single poem."""
PREFIX_SEPARATOR = ":"


@dataclass(frozen=True)
class Provider:
    """An OpenAI-compatible endpoint and how to authenticate with it."""

    name: str
    base_url: str
    key_env: str
    """Environment variable that holds the API key."""
    base_url_env: str | None = None
    """Environment variable that overrides `base_url`, if any."""
    max_tokens_param: str = "max_tokens"
    """OpenAI's reasoning models reject `max_tokens` and want `max_completion_tokens`."""
    extra_body: Mapping[str, object] = field(default_factory=dict)
    """Sent with every chat request."""
    headers: Mapping[str, str] = field(default_factory=dict)
    """Sent with every request."""


GATEWAY = Provider(
    name="gateway",
    base_url="http://localhost:4000/v1",  # a local `kubectl port-forward` to the gateway
    key_env="LITELLM_KEY",
    base_url_env="LITELLM_BASE_URL",
    extra_body={"disable_fallbacks": True},  # the answer must really come from the model we asked for
)

PROVIDERS = {
    provider.name: provider
    for provider in (
        Provider(
            "anthropic",
            "https://api.anthropic.com/v1/",
            "ANTHROPIC_API_KEY",
            headers={"anthropic-version": "2023-06-01"},  # chat works without it, listing models doesn't
        ),
        Provider("openai", "https://api.openai.com/v1", "OPENAI_API_KEY", max_tokens_param="max_completion_tokens"),
        Provider("mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY"),
        Provider("google", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    )
}
"""Providers that can be called directly, by the prefix used in model names."""


def route(model: str) -> tuple[Provider, str]:
    """The provider that serves `model`, and the model's name at that provider (without the prefix)."""
    prefix, separator, name = model.partition(PREFIX_SEPARATOR)
    if separator and prefix in PROVIDERS:
        return PROVIDERS[prefix], name
    return GATEWAY, model


def routes() -> list[Provider]:
    """The gateway first, then every direct provider, whether or not its key is set."""
    return [GATEWAY, *PROVIDERS.values()]


def has_key(provider: Provider) -> bool:
    """Whether the provider's API key is set in the environment; it isn't checked to work."""
    return bool(os.environ.get(provider.key_env))


@cache
def client(provider: str) -> OpenAI:
    """One client per provider (`"gateway"` or a key of `PROVIDERS`), shared by all threads."""
    spec = GATEWAY if provider == GATEWAY.name else PROVIDERS[provider]
    key = os.environ.get(spec.key_env)
    if not key:
        raise RuntimeError(f"{spec.key_env} is not set; it is needed for {spec.name} models (see the README).")
    base_url = os.environ.get(spec.base_url_env, spec.base_url) if spec.base_url_env else spec.base_url
    log.info("%s at %s", spec.name, base_url)
    return OpenAI(
        base_url=base_url,
        api_key=key,
        default_headers=dict(spec.headers) or None,
        timeout=TIMEOUT_SECONDS,
        max_retries=1,
    )
