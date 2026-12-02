"""Routes a model name to the LiteLLM gateway, or to a provider directly with a `provider:name` prefix.

The separator is a colon because gateway names already contain slashes (`openai/gpt-oss-120b`).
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
MAX_RETRIES = 4
"""Retries with backoff on rate limits, timeouts and connection errors; a busy deployment answers 429 for a while."""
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
    base_url="http://localhost:4000/v1",  # LiteLLM's default port; override with LITELLM_BASE_URL
    key_env="LITELLM_KEY",
    base_url_env="LITELLM_BASE_URL",
    extra_body={"disable_fallbacks": True},  # never let the gateway substitute another model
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
        raise RuntimeError(f"{spec.key_env} is not set; it is needed for {spec.name} models (see docs/running.md).")
    base_url = os.environ.get(spec.base_url_env, spec.base_url) if spec.base_url_env else spec.base_url
    log.info("%s at %s", spec.name, base_url)
    return OpenAI(
        base_url=base_url,
        api_key=key,
        default_headers=dict(spec.headers) or None,
        timeout=TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )
