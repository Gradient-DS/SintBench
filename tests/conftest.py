"""Shared fixtures. No test talks to the real gateway: model calls go through `fake_gateway` or a fake `complete`."""

from __future__ import annotations

import logging

import pytest
from support import FakeGateway

from sintbench.llm import gateway


@pytest.fixture
def fake_gateway(monkeypatch) -> FakeGateway:
    fake = FakeGateway()
    monkeypatch.setattr(gateway, "client", lambda provider="gateway": fake)
    return fake


@pytest.fixture
def restore_logging():
    """Undo `setup_logging`, which replaces the root logger's handlers (pytest's capture handler included)."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    noisy = {name: logging.getLogger(name).level for name in ("httpx", "httpcore", "openai", "phonemizer")}
    yield
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)
    for name, lvl in noisy.items():
        logging.getLogger(name).setLevel(lvl)
