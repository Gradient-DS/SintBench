"""Label the scraped human poems with an LLM: real surprise poem or not, clean or not, recipient, roast level.

Usage:
    op run --env-file=secrets.env -- uv run python scripts/bench/label_human_poems.py [--model M] [--limit N]
    uv run python scripts/bench/label_human_poems.py --from-file labels.jsonl --labeller NAME   # no gateway

--from-file applies labels made elsewhere (by hand, or by an assistant reading the poems): one JSON object per line,
{"id": ..., "surprise_poem": ..., "clean": ..., "recipient": ..., "relation": ..., "roast_level": ...}.

Labels every kept poem in data/private/human_poems.json that has no label yet, then moves poems labelled as not a
surprise poem to "rejected". Answers are cached in results/cache/label/. Labels and manual decisions survive a
re-scrape. Poems labelled "clean": false still contain chat or an introduction: fix or drop them by hand.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path

from sintbench.human.collection import save, split_kept
from sintbench.human.label import LABEL_MODEL, label_poem, load_label_file
from sintbench.llm import map_concurrently
from sintbench.log import setup_logging
from sintbench.paths import HUMAN_POEMS_PATH

log = logging.getLogger("label_human_poems")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=LABEL_MODEL)
    parser.add_argument("--limit", type=int, help="label at most this many poems (for a trial run)")
    parser.add_argument("--from-file", type=Path, help="apply labels from this JSONL file instead of calling a model")
    parser.add_argument("--labeller", help="who made the --from-file labels, recorded as the label's model")
    args = parser.parse_args()
    if args.from_file and not args.labeller:
        parser.error("--from-file needs --labeller")
    setup_logging()

    collection = json.loads(HUMAN_POEMS_PATH.read_text(encoding="utf-8"))
    if args.from_file:
        given = load_label_file(args.from_file, args.labeller)
        todo = [p for p in collection["poems"] if p["id"] in given]
        unknown = set(given) - {p["id"] for p in todo}
        if unknown:
            log.warning("%d labels for poems that are not kept: %s", len(unknown), ", ".join(sorted(unknown)))
        results = [given[p["id"]] for p in todo]
    else:
        todo = [p for p in collection["poems"] if not p.get("label")][: args.limit]
        log.info("labelling %d of %d kept poems with %s", len(todo), len(collection["poems"]), args.model)
        results = map_concurrently(lambda poem: label_poem(poem["text"], args.model), todo)
    for poem, result in zip(todo, results, strict=True):
        if isinstance(result, Exception):
            log.warning("%s: %s", poem["id"], result)
            continue
        poem["label"] = asdict(result)
        poem["recipient"] = result.recipient

    collection["poems"], newly_rejected = split_kept(collection["poems"])
    collection["rejected"] += newly_rejected
    save(collection, HUMAN_POEMS_PATH)

    print(f"{len(collection['poems'])} poems kept, {len(newly_rejected)} dropped as not a surprise poem")
    unclean = [p["id"] for p in collection["poems"] if p.get("label") and not p["label"]["clean"]]
    print(f"{len(unclean)} kept poems still contain chat or an introduction: " + ", ".join(unclean))
    levels = [p["label"]["roast_level"] for p in collection["poems"] if p.get("label")]
    print("roast levels: " + ", ".join(f"{lvl}: {levels.count(lvl)}" for lvl in range(4)))


if __name__ == "__main__":
    main()
