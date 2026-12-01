"""Where things live in the repository. All paths are absolute, so scripts and notebooks work from any directory."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRETS_PATH = ROOT / "secrets.env"
"""Gitignored: API keys, or 1Password references to them (see `secrets.env.example`)."""

BENCHMARK_DIR = ROOT / "benchmark"
"""What defines a run: the challenges and the model lineup."""
CHALLENGES_PATH = BENCHMARK_DIR / "challenges.yaml"
MODELS_PATH = BENCHMARK_DIR / "models.yaml"
HUMAN_SOURCES_PATH = BENCHMARK_DIR / "human_sources.yaml"
"""Where the human-written reference poems come from: URLs, snapshots and selectors, no poem text."""

DATA_DIR = ROOT / "data"
LABELS_DIR = DATA_DIR / "labels"
"""Hand labels used to validate the scoring, such as the rhyme pairs."""
PRIVATE_DIR = DATA_DIR / "private"
"""Gitignored: real poems with real names. Never commit or publish."""
HUMAN_POEMS_PATH = PRIVATE_DIR / "human_poems.json"
"""Scraped human-written reference poems (copyrighted, may name real people)."""

RESULTS_DIR = ROOT / "results"
"""Gitignored: generated poems, scores and run outputs."""
CACHE_DIR = RESULTS_DIR / "cache"
"""Cached model answers, one subfolder per purpose (e.g. `judge`)."""
RUNS_DIR = RESULTS_DIR / "runs"
"""Committed: the output of full runs (poems, verdicts, scores), one folder per run. The rest of results/ is not."""
SCRAPE_CACHE_DIR = CACHE_DIR / "scrape"
"""Fetched web pages for the human reference set, so re-running the scraper needs no network."""
