"""Send one challenge to several models at once and score the poems.

Usage:
    uv run python scripts/bench/try_models.py --list
    uv run python scripts/bench/try_models.py [--challenge sb-001] [--models a b c]
        [--out results/try.json]

The --out file is a poem collection, as read by scripts/dev/score_poems.py.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from sintbench.challenges import GENERATION_MAX_TOKENS, load_challenges, render_prompt
from sintbench.llm import complete, list_models, load_secrets, map_concurrently
from sintbench.log import setup_logging
from sintbench.rules import clean_poem, score_rules

log = logging.getLogger("try_models")

DEFAULT_MODELS = ["openai/gpt-oss-120b", "zai-org/GLM-5.3", "claude-sonnet-4-6"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="list the models your keys can reach and exit")
    parser.add_argument("--challenge", default="sb-001", help="challenge id from benchmark/challenges.yaml")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--out", type=Path, help="save the poems as JSON")
    parser.add_argument("--log-file", type=Path, help="also write logs to this file")
    args = parser.parse_args()
    setup_logging(log_file=args.log_file)
    load_secrets()

    if args.list:
        print("\n".join(list_models()))
        return

    challenge = load_challenges()[args.challenge]
    system, user = render_prompt(challenge)
    scheme = challenge.scoring_scheme
    log.info("challenge %s (%s, %s lines), %d models", challenge.id, scheme, challenge.lines, len(args.models))

    completions = map_concurrently(
        lambda model: complete(model, system, user, max_tokens=GENERATION_MAX_TOKENS), args.models
    )

    poems = []
    for model, completion in zip(args.models, completions, strict=True):
        if isinstance(completion, Exception):
            continue  # complete() already logged the error
        text = clean_poem(completion.text)
        if not text:
            log.error("%s: no poem in the answer (empty, or reasoning that can't be separated from it)", model)
            continue
        rules = score_rules(text, scheme, lines_asked=challenge.lines)
        if rules.lines_written != challenge.lines:
            log.warning("%s: wrote %d lines, asked for %d", model, rules.lines_written, challenge.lines)
        print(f"== {model}\n{text}")
        print(
            f"\n({rules.lines_written} lines, rhyme {rules.rhyme.score:.0%}, length balance {rules.length.score:.0%})\n"
        )
        poems.append(
            {
                "name": model,
                "model": model,
                "challenge": challenge.id,
                "text": text,
                "seconds": round(completion.seconds, 1),
                "prompt_tokens": completion.prompt_tokens,
                "completion_tokens": completion.completion_tokens,
            }
        )

    if len(poems) < len(args.models):
        log.error("%d of %d models failed", len(args.models) - len(poems), len(args.models))

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        collection = {
            "collection": f"try_models {datetime.now(UTC).isoformat(timespec='seconds')}",
            "prompt": {"challenge": challenge.id, "system": system, "user": user, "scheme": scheme},
            "poems": poems,
        }
        args.out.write_text(json.dumps(collection, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        log.info("saved %d poems to %s", len(poems), args.out)


if __name__ == "__main__":
    main()
