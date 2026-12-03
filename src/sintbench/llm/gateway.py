"""Chat completions with a disk answer cache and a process-wide concurrency cap. See docs/running.md.

Threads, not asyncio, so it also works inside Jupyter's event loop.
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
from pathlib import Path

from openai import APIConnectionError, APITimeoutError

from sintbench.llm.providers import GATEWAY, PREFIX_SEPARATOR, client, has_key, route, routes

log = logging.getLogger(__name__)

MAX_CONCURRENCY = int(os.environ.get("SINTBENCH_MAX_CONCURRENCY", "20"))

_request_slots = threading.BoundedSemaphore(MAX_CONCURRENCY)
"""Caps requests in flight for the whole process, however many thread pools are calling `complete`."""


ROUTE_DOWN_AFTER = 10
"""Connection errors in a row after which a route counts as down for the rest of the process."""
_connection_errors: dict[str, int] = {}
_connection_errors_lock = threading.Lock()


class RouteDownError(RuntimeError):
    """A route stopped accepting connections, so calls to it are refused without trying."""


def _count_connection_error(route_name: str, failed: bool) -> None:
    with _connection_errors_lock:
        _connection_errors[route_name] = _connection_errors.get(route_name, 0) + 1 if failed else 0


@dataclass(frozen=True)
class Completion:
    """One model answer, with timing and token usage."""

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


def list_models() -> list[str]:
    """Models on every route that has a key: gateway names as they are, direct ones with their provider prefix.

    A route that has a key but can't be reached (e.g. unreachable) is logged and skipped.
    """
    configured = [provider for provider in routes() if has_key(provider)]
    if not configured:
        raise RuntimeError("no API key is set for the gateway or any provider; see docs/running.md.")
    names = []
    for provider in configured:
        prefix = "" if provider is GATEWAY else provider.name + PREFIX_SEPARATOR
        try:
            names += [prefix + m.id for m in client(provider.name).models.list()]
        except Exception as error:
            log.error("%s: could not list models: %s", provider.name, error)
    return sorted(names)


def model_info() -> list[dict]:
    """The gateway's model metadata (LiteLLM `/model/info`), including prices per token where it knows them."""
    return client(GATEWAY.name).get("/model/info", cast_to=object)["data"]


def message_text(content: str | list | None) -> str:
    """The answer text. Some providers (Mistral's reasoning models) send a list of blocks; thinking is dropped."""
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if block.get("type") == "text").strip()
    return (content or "").strip()


def cache_key(model: str, system: str, user: str, max_tokens: int | None = None) -> str:
    """Cache file stem: a hash of everything that shapes the answer, so a changed prompt never hits a stale entry."""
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
    """One chat completion with provider defaults for sampling.

    Safe to call from many threads; at most `MAX_CONCURRENCY` requests run at once.

    Args:
        model: model name (see `providers.route`).
        max_tokens: cap on output tokens, reasoning included for most reasoning models. None uses the provider's
            default, which leaves the cost of a call unbounded.
        cache_dir: reuse and store answers here. None disables caching.
        refresh: ignore a cached answer and overwrite it, e.g. when the cached answer turned out to be unusable.
    """
    cache_path = cache_dir / f"{cache_key(model, system, user, max_tokens)}.json" if cache_dir else None
    if cache_path and cache_path.exists() and not refresh:
        log.debug("%s: cached answer %s", model, cache_path.name)
        return Completion(**json.loads(cache_path.read_text(encoding="utf-8")) | {"cached": True})

    provider, name = route(model)
    extra = {provider.max_tokens_param: max_tokens} if max_tokens is not None else {}
    if provider.extra_body:
        extra["extra_body"] = dict(provider.extra_body)
    if _connection_errors.get(provider.name, 0) >= ROUTE_DOWN_AFTER:
        raise RouteDownError(
            f"{provider.name} is unreachable ({ROUTE_DOWN_AFTER} connection errors in a row); start the run again "
            "when it is back"
        )
    with _request_slots:
        log.info("%s: requesting completion", model)
        start = time.perf_counter()
        try:
            response = client(provider.name).chat.completions.create(
                model=name,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **extra,
            )
        except Exception as error:
            log.error("%s: failed after %.1fs: %s", model, time.perf_counter() - start, error)
            refused = isinstance(error, APIConnectionError) and not isinstance(error, APITimeoutError)
            _count_connection_error(provider.name, failed=refused)
            raise
        _count_connection_error(provider.name, failed=False)
    usage = response.usage
    choice = response.choices[0]
    completion = Completion(
        model=model,
        text=message_text(choice.message.content),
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
