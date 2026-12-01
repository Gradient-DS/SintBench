"""Test helpers shared across test folders (importable because `tests/` is on the pytest pythonpath)."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from types import SimpleNamespace

from sintbench.judges import DIMENSION_KEYS


def verdict_json(score: int = 4) -> str:
    """A judge answer that scores every dimension `score`."""
    return json.dumps({key: {"reason": f"{key} reason", "score": score} for key in DIMENSION_KEYS})


@dataclass
class FakeGateway:
    """Stands in for the OpenAI client: answers chat completions from a queue and records the requests."""

    answers: deque = field(default_factory=deque)
    requests: list[dict] = field(default_factory=list)
    model_ids: list[str] = field(default_factory=list)
    info: list[dict] = field(default_factory=list)

    def answer(self, content: str | None, finish_reason: str = "stop", usage: tuple[int, int] | None = (3, 2)):
        self.answers.append((content, finish_reason, usage))

    def fail(self, error: Exception):
        self.answers.append(error)

    # The parts of the OpenAI client that gateway.py uses.
    def _create(self, **kwargs):
        self.requests.append(kwargs)
        item = self.answers.popleft()
        if isinstance(item, Exception):
            raise item
        content, finish_reason, usage = item
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)],
            usage=SimpleNamespace(prompt_tokens=usage[0], completion_tokens=usage[1]) if usage else None,
        )

    @property
    def chat(self):
        return SimpleNamespace(completions=SimpleNamespace(create=self._create))

    @property
    def models(self):
        return SimpleNamespace(list=lambda: [SimpleNamespace(id=m) for m in self.model_ids])

    def get(self, path: str, cast_to=object):
        assert path == "/model/info"
        return {"data": self.info}
