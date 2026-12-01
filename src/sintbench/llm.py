"""Call models through Gradient's LiteLLM gateway (OpenAI-compatible API).

Configuration comes from the environment:

- `LITELLM_BASE_URL`: defaults to `http://localhost:4000/v1`, i.e. a local `kubectl port-forward` to the gateway.
- `LITELLM_KEY`: a LiteLLM virtual key (required).
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from functools import cache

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


def complete(model: str, system: str, user: str) -> Completion:
    """One chat completion with provider defaults for sampling; LiteLLM fallbacks are disabled so the answer really
    comes from `model`."""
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
    return completion
