"""Score how well a poem follows an instructed rhyme scheme.

The scheme (e.g. "AABB", "ABAB") repeats over the poem; each repetition is a stanza. Within a stanza, lines with the
same letter must rhyme (required pairs) and lines with different letters must not (forbidden pairs). A letter "x"
marks a free line that is neither.

Scoring, per `docs/benchmark-design.md` §4.1:

- required score: perfect rhyme counts 1, near rhyme 0.5, anything else 0;
- violations: forbidden pairs that rhyme perfectly (near rhymes between them are not penalized);
- score = required score × (1 − share of forbidden pairs that are violations).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from sintbench.rules.rhyme import RhymeKind, RhymeResult, rhymes

FREE = "x"
SALUTATION = re.compile(r"^(lieve|beste|hoi|hallo|dag)\b[^,.!?:;]*[,.!:]?$", re.IGNORECASE)
REQUIRED_CREDIT = {RhymeKind.PERFECT: 1.0, RhymeKind.NEAR: 0.5}


@dataclass(frozen=True)
class PairResult:
    """One pair of lines within a stanza, required or forbidden to rhyme."""

    i: int
    j: int
    result: RhymeResult
    """Rhyme result for lines `i` and `j` (0-based indices into the scored lines)."""


@dataclass(frozen=True)
class SchemeScore:
    """How well a poem follows a rhyme scheme; see the module docstring for the scoring."""

    scheme: str
    lines: tuple[str, ...]
    required: tuple[PairResult, ...]
    forbidden: tuple[PairResult, ...]

    @property
    def required_score(self) -> float:
        """Mean credit of the required pairs (perfect 1, near 0.5), 0-1; 0.0 when there are none."""
        if not self.required:
            return 0.0
        return sum(REQUIRED_CREDIT.get(p.result.kind, 0.0) for p in self.required) / len(self.required)

    @property
    def violations(self) -> tuple[PairResult, ...]:
        """Forbidden pairs that rhyme perfectly."""
        return tuple(p for p in self.forbidden if p.result.kind == RhymeKind.PERFECT)

    @property
    def violation_rate(self) -> float:
        """Share of forbidden pairs that are violations; 0.0 when there are none."""
        return len(self.violations) / len(self.forbidden) if self.forbidden else 0.0

    @property
    def score(self) -> float:
        """Scheme score, 0-1: the required score scaled down by the violation rate."""
        return self.required_score * (1 - self.violation_rate)

    @property
    def exact(self) -> bool:
        """Every required pair rhymes (perfect or near) and no forbidden pair rhymes perfectly."""
        return bool(self.required) and all(p.result.rhymes for p in self.required) and not self.violations


def scoring_scheme(scheme: str) -> str:
    """The scheme to score with, where letters without a partner become free lines.

    A letter that occurs only once per stanza (A and C in ABCB) has no partner, so it becomes a free line instead of a
    line that must not rhyme.

    Works for the common schemes and for a poem's own form, e.g. "ABBCCDD" for an opening line followed by couplets.
    """
    scheme = scheme.strip()
    if not re.fullmatch(r"[A-Za-z]+", scheme):
        raise ValueError(f"a rhyme scheme is letters only, with {FREE!r} for a free line: {scheme!r}")
    counts = Counter(scheme)
    return "".join(c if c != FREE and counts[c] > 1 else FREE for c in scheme)


def poem_lines(text: str, drop_salutation: bool = True) -> list[str]:
    """Split a poem into non-empty lines, optionally dropping a short opening like "Lieve Noor,".

    Only a salutation that is a line of its own is dropped; "Lieve Berend, de Sint weet het al lang:" is a verse line
    and is kept.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if drop_salutation and lines and SALUTATION.match(lines[0]) and len(lines[0].split()) <= 3:
        lines = lines[1:]
    return lines


def score_scheme(lines: list[str], scheme: str) -> SchemeScore:
    """Score `lines` against `scheme`, which repeats in stanzas of `len(scheme)` lines."""
    scheme = scheme.strip()
    if not scheme:
        raise ValueError("scheme must not be empty")
    size = len(scheme)
    required, forbidden = [], []
    for start in range(0, len(lines), size):
        stanza = range(start, min(start + size, len(lines)))
        for i, j in combinations(stanza, 2):
            a, b = scheme[i - start], scheme[j - start]
            if FREE in (a.lower(), b.lower()):
                continue
            pair = PairResult(i, j, rhymes(lines[i], lines[j]))
            (required if a == b else forbidden).append(pair)
    return SchemeScore(scheme=scheme, lines=tuple(lines), required=tuple(required), forbidden=tuple(forbidden))
