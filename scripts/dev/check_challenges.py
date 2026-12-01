"""Validate the challenge set and show its distribution, or print the prompt for one challenge.

Usage:
    uv run python scripts/dev/check_challenges.py             # validate, print counts per category and more
    uv run python scripts/dev/check_challenges.py sb-001 ...  # print the rendered prompts
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from sintbench.challenges import CATEGORIES, load_challenges, render_prompt
from sintbench.log import setup_logging
from sintbench.paths import CHALLENGES_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*", help="challenge ids to render")
    parser.add_argument("--path", type=Path, default=CHALLENGES_PATH)
    args = parser.parse_args()
    setup_logging()

    challenges = load_challenges(args.path)

    if args.ids:
        for challenge_id in args.ids:
            system, user = render_prompt(challenges[challenge_id])
            print(f"== {challenge_id}\n[system]\n{system}\n\n[user]\n{user}\n")
        return

    categories = Counter(c.category for c in challenges)
    print(f"{len(challenges)} challenges, all valid\n")
    print("category:     " + ", ".join(f"{k} {categories[k]}" for k in CATEGORIES))
    for label, counter in [
        ("rhyme scheme:", Counter(c.rhyme_scheme for c in challenges)),
        ("lines:       ", Counter(c.lines for c in challenges)),
        ("roast level: ", Counter(c.roast_level for c in challenges)),
    ]:
        print(f"{label} " + ", ".join(f"{k} {n}" for k, n in sorted(counter.items())))
    print(f"hidden gift:  {sum(c.gift.hide for c in challenges)}")
    print(f"must include: {sum(bool(c.must_include) for c in challenges)}")
    print(f"acrostic:     {sum(bool(c.acrostic) for c in challenges)}")


if __name__ == "__main__":
    main()
