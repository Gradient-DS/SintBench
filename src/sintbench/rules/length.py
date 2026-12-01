"""Form checks that don't depend on rhyme: line length balance between rhyme partners."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from statistics import mean

from sintbench.rules.rhyme import normalize_words, phonemize_words

MAX_SYLLABLE_DIFF = 3
"""Rhyme partners may differ by this many syllables and still count as balanced."""


def syllable_count(line: str) -> int:
    """Number of syllables, counted as vowels in espeak's transcription (diphthongs count once)."""
    return sum(p.is_vowel for p in phonemize_words(tuple(normalize_words(line))))


@dataclass(frozen=True)
class LengthPair:
    """Syllable counts of two rhyme partners; `i` and `j` are 0-based line indices."""

    i: int
    j: int
    syllables_i: int
    syllables_j: int

    @property
    def diff(self) -> int:
        """Absolute difference, in syllables."""
        return abs(self.syllables_i - self.syllables_j)


@dataclass(frozen=True)
class LengthBalance:
    """Syllable balance between the rhyme partners of a poem."""

    pairs: tuple[LengthPair, ...]
    max_diff: int

    @property
    def unbalanced(self) -> tuple[LengthPair, ...]:
        """Pairs that differ by more than `max_diff` syllables, or where a line is missing (no syllables)."""
        return tuple(p for p in self.pairs if p.diff > self.max_diff or not (p.syllables_i and p.syllables_j))

    @property
    def score(self) -> float:
        """Share of pairs whose syllable counts differ by at most `max_diff`; 0.0 when there are no pairs."""
        return 1 - len(self.unbalanced) / len(self.pairs) if self.pairs else 0.0

    @property
    def mean_diff(self) -> float:
        """Average difference in syllables; 0.0 when there are no pairs."""
        return mean(p.diff for p in self.pairs) if self.pairs else 0.0


def length_balance(
    lines: list[str], pairs: Iterable[tuple[int, int]], max_diff: int = MAX_SYLLABLE_DIFF
) -> LengthBalance:
    """Compare syllable counts of the given line pairs (usually the rhyme partners of a scheme)."""
    counts = [syllable_count(line) for line in lines]
    return LengthBalance(
        pairs=tuple(LengthPair(i, j, counts[i], counts[j]) for i, j in pairs),
        max_diff=max_diff,
    )
