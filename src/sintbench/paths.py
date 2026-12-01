"""Where things live in the repository. All paths are absolute, so scripts and notebooks work from any directory."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BENCHMARK_DIR = ROOT / "benchmark"
"""What defines a run: the challenges and the model lineup."""
CHALLENGES_PATH = BENCHMARK_DIR / "challenges.yaml"
MODELS_PATH = BENCHMARK_DIR / "models.yaml"

DATA_DIR = ROOT / "data"
LABELS_DIR = DATA_DIR / "labels"
"""Hand labels used to validate the scoring, such as the rhyme pairs."""
PRIVATE_DIR = DATA_DIR / "private"
"""Gitignored: real poems with real names. Never commit or publish."""

RESULTS_DIR = ROOT / "results"
"""Gitignored: generated poems, scores and run outputs."""
CACHE_DIR = RESULTS_DIR / "cache"
"""Cached model answers, one subfolder per purpose (e.g. `judge`)."""
