"""Call models through Gradient's LiteLLM gateway (OpenAI-compatible API).

Configuration comes from the environment:

- `LITELLM_BASE_URL`: defaults to `http://localhost:4000/v1`, i.e. a local `kubectl port-forward` to the gateway.
- `LITELLM_KEY`: a LiteLLM virtual key (required).

Completions can be cached on disk (`cache_dir`), keyed by model and prompts, so re-running an analysis or a notebook
doesn't pay for the same call twice. Changing a prompt changes the key, so stale answers are never reused.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from openai import OpenAI

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:4000/v1"
TIMEOUT_SECONDS = 300
"""Reasoning models can take minutes for a single poem."""


@dataclass(frozen=True)
class Completion:
    model: str
    text: str
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    """Includes reasoning tokens for models that report them as part of the completion."""
    cached: bool = False
    """True when the answer came from the disk cache; `seconds` and tokens are then those of the original call."""


@cache
def client() -> OpenAI:
    key = os.environ.get("LITELLM_KEY")
    if not key:
        raise RuntimeError("LITELLM_KEY is not set; see the README for running with `op run`.")
    base_url = os.environ.get("LITELLM_BASE_URL", DEFAULT_BASE_URL)
    log.info("LiteLLM gateway at %s", base_url)
    return OpenAI(base_url=base_url, api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)


def list_models() -> list[str]:
    return sorted(m.id for m in client().models.list())


def cache_key(model: str, system: str, user: str) -> str:
    return hashlib.sha256(json.dumps([model, system, user]).encode()).hexdigest()[:32]


def complete(model: str, system: str, user: str, *, cache_dir: Path | None = None, refresh: bool = False) -> Completion:
    """One chat completion with provider defaults for sampling; LiteLLM fallbacks are disabled so the answer really
    comes from `model`.

    Args:
        cache_dir: reuse and store answers here. None disables caching.
        refresh: ignore a cached answer and overwrite it, e.g. when the cached answer turned out to be unusable.
    """
    cache_path = cache_dir / f"{cache_key(model, system, user)}.json" if cache_dir else None
    if cache_path and cache_path.exists() and not refresh:
        log.debug("%s: cached answer %s", model, cache_path.name)
        return Completion(**json.loads(cache_path.read_text(encoding="utf-8")) | {"cached": True})

    log.info("%s: requesting completion", model)
    start = time.perf_counter()
    try:
        response = client().chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            extra_body={"disable_fallbacks": True},
        )
    except Exception as error:
        log.error("%s: failed after %.1fs: %s", model, time.perf_counter() - start, error)
        raise
    usage = response.usage
    completion = Completion(
        model=model,
        text=(response.choices[0].message.content or "").strip(),
        seconds=time.perf_counter() - start,
        prompt_tokens=usage.prompt_tokens if usage else None,
        completion_tokens=usage.completion_tokens if usage else None,
    )
    if not completion.text:
        log.warning("%s: empty answer (finish reason %s)", model, response.choices[0].finish_reason)
    log.info(
        "%s: done in %.1fs, %s in / %s out tokens",
        model,
        completion.seconds,
        completion.prompt_tokens,
        completion.completion_tokens,
    )
    if cache_path and completion.text:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(asdict(completion), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return completion
