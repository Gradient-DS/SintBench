"""Score adherence to a repeating rhyme scheme; `x` marks a free line. See docs/scoring.md."""

from __future__ import annotations

import re
import string
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from sintbench.rules.rhyme import RhymeKind, RhymeResult, rhymes

FREE = "x"
RHYME_WINDOW = 2
"""How many lines back or ahead `detect_scheme` looks for a rhyme partner: 1 finds couplets, 2 also cross rhyme."""
GROUP_LETTERS = [c for c in string.ascii_uppercase + string.ascii_lowercase if c.lower() != FREE]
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
    """How well a poem follows a rhyme scheme; scoring is described in docs/scoring.md."""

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
    """The scheme to score with: a letter without a partner in its stanza becomes a free line."""
    scheme = scheme.strip()
    if not re.fullmatch(r"[A-Za-z]+", scheme):
        raise ValueError(f"a rhyme scheme is letters only, with {FREE!r} for a free line: {scheme!r}")
    counts = Counter(scheme)
    return "".join(c if c != FREE and counts[c] > 1 else FREE for c in scheme)


def poem_lines(text: str, drop_salutation: bool = True) -> list[str]:
    """Split a poem into lines that hold a word, optionally dropping a short opening like "Lieve Noor,".

    Lines without a word, such as a `---` between stanzas, are never verse and would shift every stanza after them.
    Only a salutation that is a line of its own is dropped; "Lieve Berend, de Sint weet het al lang:" is a verse line
    and is kept.
    """
    lines = [line.strip() for line in text.splitlines() if re.search(r"\w", line)]
    if drop_salutation and lines and SALUTATION.match(lines[0]) and len(lines[0].split()) <= 3:
        lines = lines[1:]
    return lines


def detect_scheme(lines: list[str], window: int = RHYME_WINDOW) -> SchemeScore:
    """Score a poem that was given no scheme: every line should rhyme with a line at most `window` lines away.

    For poems written outside the benchmark, which mix forms freely: couplets, cross rhyme and runs like AAABBB all
    count, and a line without a partner nearby (the B in AABCC) scores 0. The result has one required pair per
    line, the line with its best partner, so the score is the mean credit over the lines. Its `scheme` gives every
    group of rhyming lines a letter and marks lines without a partner as free.
    """
    required = []
    for i in range(len(lines)):
        nearby = [j for j in range(max(0, i - window), min(len(lines), i + window + 1)) if j != i]
        pairs = [PairResult(min(i, j), max(i, j), rhymes(lines[min(i, j)], lines[max(i, j)])) for j in nearby]
        if pairs:  # the best rhyme; of equally good ones the nearest line
            required.append(max(pairs, key=lambda p: (REQUIRED_CREDIT.get(p.result.kind, 0.0), p.i - p.j)))

    group = list(range(len(lines)))
    for pair in required:
        if pair.result.rhymes:
            old, new = group[pair.j], group[pair.i]
            group = [new if g == old else g for g in group]
    rhymed = {i for pair in required if pair.result.rhymes for i in (pair.i, pair.j)}
    letters: dict[int, str] = {}
    for i in sorted(rhymed):
        letters.setdefault(group[i], GROUP_LETTERS[len(letters) % len(GROUP_LETTERS)])
    scheme = "".join(letters[group[i]] if i in rhymed else FREE for i in range(len(lines)))
    return SchemeScore(scheme=scheme, lines=tuple(lines), required=tuple(required), forbidden=())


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
