"""Logging setup for scripts.

Library modules only call `logging.getLogger(__name__)`; scripts call `setup_logging()` once at startup. Logs go to
stderr, so a script's real output (poems, reports) on stdout stays clean, and optionally to a file as well.

The level comes from the `level` argument, else the `SINTBENCH_LOG_LEVEL` environment variable, else INFO.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
DATE_FORMAT = "%H:%M:%S"
NOISY_LOGGERS = ("httpx", "httpcore", "openai", "phonemizer")
"""Third-party loggers that log every request at INFO; kept at WARNING."""


def setup_logging(level: str | None = None, log_file: Path | None = None) -> None:
    """Log to stderr, and to `log_file` as well if given; replaces any handlers set up before."""
    level = (level or os.environ.get("SINTBENCH_LOG_LEVEL") or "INFO").upper()
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(level=level, format=FORMAT, datefmt=DATE_FORMAT, handlers=handlers, force=True)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(max(logging.WARNING, logging.getLogger().level))
