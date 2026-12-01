"""All rule-based scores for one poem in one call, plus a per-line view for inspection and charts."""

from __future__ import annotations

from dataclasses import dataclass

from sintbench.rules.length import MAX_SYLLABLE_DIFF, LengthBalance, length_balance, syllable_count
from sintbench.rules.rhyme import RhymeKind, line_ending
from sintbench.rules.scheme import FREE, SchemeScore, poem_lines, score_scheme

KIND_ORDER = (RhymeKind.PERFECT, RhymeKind.NEAR, RhymeKind.IDENTICAL, RhymeKind.NONE)
"""Best to worst; a line in several required pairs (AAAA) shows its best rhyme."""


@dataclass(frozen=True)
class RuleScores:
    """All rule-based scores for one poem; `lines` are the scored lines, without a dropped salutation."""

    lines: tuple[str, ...]
    rhyme: SchemeScore
    length: LengthBalance


@dataclass(frozen=True)
class LineDetail:
    """One poem line with its rhyme and length details, for inspection and charts."""

    number: int
    """1-based line number."""
    text: str
    letter: str
    """Scheme letter for this line; `x` for a free line."""
    ending: str
    """IPA of the line ending, with the compared rime in brackets."""
    syllables: int
    partner: int | None
    """1-based number of the line it rhymes best with among its required partners; None for a free line."""
    kind: RhymeKind | None
    """Rhyme kind with `partner`; None for a free line."""
    violation: bool
    """Rhymes perfectly with a line it must not rhyme with."""


def score_rules(text: str, scheme: str, max_diff: int = MAX_SYLLABLE_DIFF) -> RuleScores:
    """Rhyme scheme adherence and length balance of rhyme partners."""
    lines = poem_lines(text)
    rhyme = score_scheme(lines, scheme)
    length = length_balance(lines, [(p.i, p.j) for p in rhyme.required], max_diff)
    return RuleScores(lines=tuple(lines), rhyme=rhyme, length=length)


def line_details(scores: RuleScores) -> list[LineDetail]:
    """Per-line view of `scores`, one entry per scored line."""
    best: dict[int, tuple[int, RhymeKind]] = {}
    for pair in scores.rhyme.required:
        for line, partner in ((pair.i, pair.j), (pair.j, pair.i)):
            current = best.get(line)
            if current is None or KIND_ORDER.index(pair.result.kind) < KIND_ORDER.index(current[1]):
                best[line] = (partner, pair.result.kind)
    violating = {i for p in scores.rhyme.violations for i in (p.i, p.j)}
    scheme = scores.rhyme.scheme
    details = []
    for i, text in enumerate(scores.lines):
        partner, kind = best.get(i, (None, None))
        details.append(
            LineDetail(
                number=i + 1,
                text=text,
                letter=scheme[i % len(scheme)] if scheme else FREE,
                ending=line_ending(text).ipa,
                syllables=syllable_count(text),
                partner=partner + 1 if partner is not None else None,
                kind=kind,
                violation=i in violating,
            )
        )
    return details
