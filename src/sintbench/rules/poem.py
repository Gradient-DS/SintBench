"""All rule-based scores for one poem in one call, plus a per-line view for inspection and charts."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sintbench.rules.length import MAX_SYLLABLE_DIFF, LengthBalance, length_balance, syllable_count
from sintbench.rules.rhyme import RhymeKind, line_ending
from sintbench.rules.scheme import FREE, SchemeScore, detect_scheme, poem_lines, score_scheme

KIND_ORDER = (RhymeKind.PERFECT, RhymeKind.NEAR, RhymeKind.IDENTICAL, RhymeKind.NONE)
"""Best to worst; a line in several required pairs (AAAA) shows its best rhyme."""


REASONING_BLOCK = re.compile(r"<(think|thinking|thought|reasoning)>.*?</\1>", re.DOTALL | re.IGNORECASE)
REASONING_END = re.compile(r".*</(think|thinking|thought|reasoning)>", re.DOTALL | re.IGNORECASE)
REASONING_MARKER = re.compile(r"<(think|thinking|thought|reasoning)>|<\|channel\|?>", re.IGNORECASE)
FENCE = re.compile(r"^\s*```.*$", re.MULTILINE)


def clean_poem(answer: str) -> str:
    """The poem in a model's answer, without leaked reasoning or code fences.

    Some served models put their reasoning in the answer itself. A closed block (`<think>...</think>`, or only the
    closing tag when the server cut the opening one) is removed. Reasoning that isn't closed, such as
    `<|channel>thought` running straight into the poem, can't be told apart from the poem: the result is then empty,
    which callers treat as a failed answer.
    """
    text = REASONING_BLOCK.sub("", answer)
    text = REASONING_END.sub("", text)
    if REASONING_MARKER.search(text):
        return ""
    return FENCE.sub("", text).strip()


@dataclass(frozen=True)
class RuleScores:
    """All rule-based scores for one poem."""

    lines: tuple[str, ...]
    """The scored lines, without a dropped salutation. With a requested line count: extra lines are left out and
    missing lines are empty strings, so they count as failed rhyme pairs."""
    rhyme: SchemeScore
    length: LengthBalance
    written: int | None = None
    """Lines the poem has, before leaving out extras or filling in missing ones; None means `len(lines)`."""
    dropped: int = 0
    """Extra lines left out to fit the requested count: a title, preamble or signature, or surplus verse."""

    @property
    def lines_written(self) -> int:
        """Lines the poem has."""
        return len(self.lines) if self.written is None else self.written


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


def score_rules(
    text: str, scheme: str | None, max_diff: int = MAX_SYLLABLE_DIFF, lines_asked: int | None = None
) -> RuleScores:
    """Rhyme scheme adherence and length balance of rhyme partners.

    Args:
        scheme: None for a poem that was given no scheme: every line then needs a partner nearby (`detect_scheme`).
        lines_asked: the line count the poem was asked to have; None scores the poem as it is. A longer poem is
            scored on the `lines_asked` consecutive lines that follow the scheme best, so a title on top doesn't
            shift every stanza. A shorter poem is filled up with empty lines, which never rhyme.
    """
    lines = poem_lines(text)
    written = len(lines)
    if scheme is None:
        rhyme = detect_scheme(lines)
    elif lines_asked is None or written == lines_asked:
        rhyme = score_scheme(lines, scheme)
    elif written < lines_asked:
        lines = lines + [""] * (lines_asked - written)
        rhyme = score_scheme(lines, scheme)
    else:
        # Ties go to the earliest window, which drops a signature rather than an opening verse.
        windows = (lines[top : top + lines_asked] for top in range(written - lines_asked + 1))
        rhyme = max((score_scheme(window, scheme) for window in windows), key=lambda s: s.score)
        lines = list(rhyme.lines)
    length = length_balance(lines, [(p.i, p.j) for p in rhyme.required], max_diff)
    return RuleScores(
        lines=tuple(lines), rhyme=rhyme, length=length, written=written, dropped=max(0, written - len(lines))
    )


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
