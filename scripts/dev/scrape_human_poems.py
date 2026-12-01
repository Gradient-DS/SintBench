"""Scrape human-written Sinterklaas poems listed in benchmark/human_sources.yaml into data/private/human_poems.json.

Usage:
    uv run python scripts/dev/scrape_human_poems.py [--source ID ...] [--offline] [--out PATH]

Pages are cached in results/cache/scrape/, so a second run (or --offline) needs no network. Manual decisions in the
output file ("manual": {"keep": false, "note": "..."}) are kept when the file is rebuilt. The poems are copyrighted
and may name real people: the output stays in the gitignored data/private/.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import replace
from pathlib import Path

from sintbench.human.collection import build, save, summary
from sintbench.human.parse import load_manifest
from sintbench.log import setup_logging
from sintbench.paths import HUMAN_POEMS_PATH, HUMAN_SOURCES_PATH

log = logging.getLogger("scrape_human_poems")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=HUMAN_SOURCES_PATH)
    parser.add_argument("--out", type=Path, default=HUMAN_POEMS_PATH)
    parser.add_argument("--source", nargs="+", help="only these source ids (the output then holds only them)")
    parser.add_argument("--offline", action="store_true", help="use cached pages only")
    args = parser.parse_args()
    setup_logging()

    manifest = load_manifest(args.manifest)
    if args.source:
        unknown = set(args.source) - {s.id for s in manifest.sources}
        if unknown:
            parser.error(f"unknown source ids: {', '.join(sorted(unknown))}")
        manifest = replace(manifest, sources=tuple(s for s in manifest.sources if s.id in args.source))

    collection, reports = build(manifest, offline=args.offline, previous=args.out)
    save(collection, args.out)
    log.info("wrote %d poems (%d rejected) to %s", len(collection["poems"]), len(collection["rejected"]), args.out)

    print(f"{'source':<28}{'pages':>6}{'failed':>7}{'found':>7}{'kept':>6}  rejected")
    for sid, r in reports.items():
        rejected = ", ".join(f"{reason} {n}" for reason, n in r.rejected.most_common())
        print(f"{sid:<28}{r.pages:>6}{r.failed_pages:>7}{r.candidates:>7}{r.kept:>6}  {rejected}")
    total = sum(r.kept for r in reports.values())
    print(f"{'total':<28}{'':>20}{total:>6}")
    for name, counts in summary(collection).items():
        print(f"{name}: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
