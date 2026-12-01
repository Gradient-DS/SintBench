"""Score poems from a JSON collection on rhyme scheme and line length balance.

Usage: uv run python scripts/dev/score_poems.py data/private/human_poems.json [--scheme auto] [--max-diff 3]

The JSON has a "poems" list; each poem has "text" and optionally "recipient", "title" and "scheme", which overrides
--scheme for that poem. A scheme is "auto" (every line needs a rhyme partner at most two lines away, whatever the
form), or a fixed one: AABB, ABAB, ABCB, AAAA, or a poem's own form such as ABBCC. In a fixed scheme a letter that
occurs once per stanza is a free line (see docs/scoring.md).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from sintbench.rules import score_rules, scoring_scheme
from sintbench.rules.length import MAX_SYLLABLE_DIFF, LengthBalance
from sintbench.rules.scheme import SchemeScore

AUTO = "auto"


def _report(name: str, score: SchemeScore, balance: LengthBalance) -> None:
    kinds = Counter(p.result.kind.value for p in score.required)
    print(
        f"\n== {name}: rhyme {score.score:.0%} (required {score.required_score:.0%}, "
        f"{len(score.violations)} violations), length balance {balance.score:.0%} "
        f"(mean diff {balance.mean_diff:.1f} syllables), {len(score.lines)} lines, scheme {score.scheme}"
    )
    print("   required pairs: " + ", ".join(f"{k} {kinds[k]}" for k in ("perfect", "near", "identical", "none")))
    for p in score.required:
        if p.result.kind.value == "perfect":
            continue
        print(f"   {p.result.kind:<9} {p.i + 1:>2}-{p.j + 1:<2} {score.lines[p.i]!r} / {score.lines[p.j]!r}")
        print(f"             {p.result.a.ipa}  |  {p.result.b.ipa}")
    for p in score.violations:
        print(f"   VIOLATION {p.i + 1:>2}-{p.j + 1:<2} {score.lines[p.i]!r} / {score.lines[p.j]!r}")
    for p in balance.unbalanced:
        print(
            f"   LENGTH    {p.i + 1:>2}-{p.j + 1:<2} {p.syllables_i} vs {p.syllables_j} syllables: "
            f"{score.lines[p.i]!r} / {score.lines[p.j]!r}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--scheme", default=AUTO, help="auto, or AABB, ABAB, ABCB, AAAA or a poem's own form")
    parser.add_argument("--max-diff", type=int, default=MAX_SYLLABLE_DIFF, help="allowed syllable difference")
    args = parser.parse_args()

    poems = json.loads(args.path.read_text(encoding="utf-8"))["poems"]
    results = []
    for poem in poems:
        name = poem.get("recipient") or poem.get("title") or poem.get("id") or "?"
        scheme = poem.get("scheme") or args.scheme
        scheme = None if scheme == AUTO else scoring_scheme(scheme)
        rules = score_rules(poem["text"], scheme, args.max_diff)
        results.append((name, rules.rhyme, rules.length))
        _report(name, rules.rhyme, rules.length)

    print(f"\n{'poem':<12}{'rhyme':>8}{'violations':>12}{'exact':>7}{'length':>8}{'mean diff':>11}")
    for name, s, b in sorted(results, key=lambda r: -r[1].score):
        print(
            f"{name:<12}{s.score:>8.0%}{len(s.violations):>12}{'yes' if s.exact else 'no':>7}"
            f"{b.score:>8.0%}{b.mean_diff:>11.1f}"
        )


if __name__ == "__main__":
    main()
