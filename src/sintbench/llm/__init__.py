"""Calling models through the LiteLLM gateway.

- `gateway`: the client, the answer cache and concurrency
- `env`: settings from an env file, with 1Password secret references
"""

from sintbench.llm.env import load_env_file
from sintbench.llm.gateway import (
    MAX_CONCURRENCY,
    Completion,
    cache_key,
    client,
    complete,
    list_models,
    map_concurrently,
    model_info,
)

__all__ = [
    "MAX_CONCURRENCY",
    "Completion",
    "cache_key",
    "client",
    "complete",
    "list_models",
    "load_env_file",
    "map_concurrently",
    "model_info",
]
