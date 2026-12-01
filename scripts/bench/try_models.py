"""Send one challenge to several models at once through LiteLLM and score the poems.

Usage:
    op run --env-file=secrets.env -- uv run python scripts/bench/try_models.py --list
    op run --env-file=secrets.env -- uv run python scripts/bench/try_models.py [--challenge sb-001] [--models a b c]
        [--out results/try.json]

The --out file uses the same format as data/private/own_poems.json, so the notebook can load it.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from sintbench.challenges import GENERATION_MAX_TOKENS, load_challenges, render_prompt
from sintbench.llm import complete, list_models, map_concurrently
from sintbench.log import setup_logging
from sintbench.rules import score_rules

log = logging.getLogger("try_models")

DEFAULT_MODELS = ["openai/gpt-oss-120b", "zai-org/GLM-5.3", "claude-sonnet-4-6"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="list the models the gateway offers and exit")
    parser.add_argument("--challenge", default="sb-001", help="challenge id from benchmark/challenges.yaml")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--out", type=Path, help="save the poems as JSON")
    parser.add_argument("--log-file", type=Path, help="also write logs to this file")
    args = parser.parse_args()
    setup_logging(log_file=args.log_file)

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
        rules = score_rules(completion.text, scheme)
        if len(rules.lines) != challenge.lines:
            log.warning("%s: wrote %d lines, asked for %d", model, len(rules.lines), challenge.lines)
        print(f"== {model}\n{completion.text}")
        print(f"\n({len(rules.lines)} lines, rhyme {rules.rhyme.score:.0%}, length balance {rules.length.score:.0%})\n")
        poems.append(
            {
                "name": model,
                "model": model,
                "challenge": challenge.id,
                "text": completion.text,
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
