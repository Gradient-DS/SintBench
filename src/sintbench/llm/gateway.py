"""Call models through Gradient's LiteLLM gateway (OpenAI-compatible API).

Configuration comes from the environment:

- `LITELLM_BASE_URL`: defaults to `http://localhost:4000/v1`, i.e. a local `kubectl port-forward` to the gateway.
- `LITELLM_KEY`: a LiteLLM virtual key (required).
- `SINTBENCH_MAX_CONCURRENCY`: requests in flight at once, across all threads (default 20).

Completions can be cached on disk (`cache_dir`), keyed by model, prompts and token limit, so re-running an analysis or
a notebook doesn't pay for the same call twice. Changing a prompt changes the key, so stale answers are never reused.

Concurrency uses threads rather than asyncio: the work is waiting on HTTP, threads work the same in scripts and in
Jupyter (which already runs an event loop), and the synchronous OpenAI client stays simple to debug.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from openai import OpenAI

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:4000/v1"
TIMEOUT_SECONDS = 300
"""Reasoning models can take minutes for a single poem."""
MAX_CONCURRENCY = int(os.environ.get("SINTBENCH_MAX_CONCURRENCY", "20"))

_request_slots = threading.BoundedSemaphore(MAX_CONCURRENCY)
"""Caps requests in flight for the whole process, however many thread pools are calling `complete`."""


@dataclass(frozen=True)
class Completion:
    model: str
    text: str
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    """Includes reasoning tokens for models that report them as part of the completion."""
    finish_reason: str | None = None
    """"length" means the answer hit `max_tokens` and is probably cut off."""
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


def model_info() -> list[dict]:
    """The gateway's model metadata (LiteLLM `/model/info`), including prices per token where it knows them."""
    return client().get("/model/info", cast_to=object)["data"]


def cache_key(model: str, system: str, user: str, max_tokens: int | None = None) -> str:
    parts = [model, system, user] + ([max_tokens] if max_tokens is not None else [])
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:32]


def complete(
    model: str,
    system: str,
    user: str,
    *,
    max_tokens: int | None = None,
    cache_dir: Path | None = None,
    refresh: bool = False,
) -> Completion:
    """One chat completion with provider defaults for sampling; LiteLLM fallbacks are disabled so the answer really
    comes from `model`. Safe to call from many threads; at most `MAX_CONCURRENCY` requests run at once.

    Args:
        max_tokens: cap on output tokens, reasoning included for most reasoning models. None uses the provider's
            default, which leaves the cost of a call unbounded.
        cache_dir: reuse and store answers here. None disables caching.
        refresh: ignore a cached answer and overwrite it, e.g. when the cached answer turned out to be unusable.
    """
    cache_path = cache_dir / f"{cache_key(model, system, user, max_tokens)}.json" if cache_dir else None
    if cache_path and cache_path.exists() and not refresh:
        log.debug("%s: cached answer %s", model, cache_path.name)
        return Completion(**json.loads(cache_path.read_text(encoding="utf-8")) | {"cached": True})

    extra = {"max_tokens": max_tokens} if max_tokens is not None else {}
    with _request_slots:
        log.info("%s: requesting completion", model)
        start = time.perf_counter()
        try:
            response = client().chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                extra_body={"disable_fallbacks": True},
                **extra,
            )
        except Exception as error:
            log.error("%s: failed after %.1fs: %s", model, time.perf_counter() - start, error)
            raise
    usage = response.usage
    choice = response.choices[0]
    completion = Completion(
        model=model,
        text=(choice.message.content or "").strip(),
        seconds=time.perf_counter() - start,
        prompt_tokens=usage.prompt_tokens if usage else None,
        completion_tokens=usage.completion_tokens if usage else None,
        finish_reason=choice.finish_reason,
    )
    if not completion.text:
        log.warning("%s: empty answer (finish reason %s)", model, choice.finish_reason)
    elif choice.finish_reason == "length":
        log.warning("%s: answer cut off at max_tokens=%s", model, max_tokens)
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


def map_concurrently[T, R](fn: Callable[[T], R], items: Iterable[T]) -> list[R | Exception]:
    """Apply `fn` to every item on a thread pool and return the results in input order.

    A failing item gives its exception as the result instead of raising, so one bad call doesn't lose the rest.
    The pool can be larger than `MAX_CONCURRENCY`: cached answers return without taking a request slot.
    """
    items = list(items)

    def safe(item: T) -> R | Exception:
        try:
            return fn(item)
        except Exception as error:
            return error

    with ThreadPoolExecutor(max_workers=max(1, min(len(items), 2 * MAX_CONCURRENCY))) as pool:
        return list(pool.map(safe, items))
