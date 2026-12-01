"""Calling models, through the LiteLLM gateway or directly at a provider.

- `gateway`: completions, the answer cache and concurrency
- `providers`: which route serves a model name, and its client
- `env`: settings from an env file, with 1Password secret references
"""

from sintbench.llm.env import load_env_file, load_secrets
from sintbench.llm.gateway import (
    MAX_CONCURRENCY,
    Completion,
    cache_key,
    complete,
    list_models,
    map_concurrently,
    model_info,
)
from sintbench.llm.providers import GATEWAY, PROVIDERS, Provider, client, route

__all__ = [
    "GATEWAY",
    "MAX_CONCURRENCY",
    "PROVIDERS",
    "Completion",
    "Provider",
    "cache_key",
    "client",
    "complete",
    "list_models",
    "load_env_file",
    "load_secrets",
    "map_concurrently",
    "model_info",
    "route",
]
