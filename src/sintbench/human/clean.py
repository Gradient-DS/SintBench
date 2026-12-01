"""Clean poem candidates and decide which ones enter the human reference set.

Automatic checks, cheapest first, each with a reason that ends up in the output file:

1. date: dated before the cutoff (unknown dates are rejected: we can't vouch for them being human);
2. template: fill-in blanks such as "[naam]" or "......";
3. length: 6–60 verse lines;
4. language: reads as Dutch (share of common Dutch function words);
5. genre: mentions Sinterklaas, Piet, a surprise, a gift or pakjesavond;
6. rhyme: the best-fitting common scheme scores at least `MIN_RHYME` (phonetic, so it runs last);
7. duplicate: near-identical to a poem kept earlier (poems get copied between sites a lot).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sintbench.human.parse import Candidate
from sintbench.rules import poem_lines, score_scheme, scoring_scheme

MIN_LINES = 6
MAX_LINES = 60
MIN_RHYME = 0.5
MIN_DUTCH = 0.12
"""Share of words that are common Dutch function words; Dutch verse is typically 0.25–0.4, English close to 0."""
DUPLICATE_JACCARD = 0.6
SHINGLE = 4

SCHEMES = {name: scoring_scheme(name) for name in ("AABB", "ABAB", "ABCB", "AAAA")}
"""Common scheme → scoring scheme, as in `Challenge.scoring_scheme` (A and C in ABCB are free lines)."""

TEMPLATE = re.compile(
    r"\[[^\]]*\]"  # [naam], [stagiaire]
    r"|(?:^|(?<=\s))[.…_]{3,}(?=[\s,.!?(]|$)"  # "Beste ......," — dots in place of a word, not "nodig...."
    r"|[(<*>]\s*[.…]*\s*(?i:naam)\s*[.…]*\s*[)>*<]"  # (naam), <...naam...>, *naam*, >naam<
    r"|\bNAAM\b",
    re.MULTILINE,
)
GENRE = re.compile(
    r"\b(sint|sinterklaas|klaas|piet|pieten|surprise|pakje|pakjes|pakjesavond|cadeau|cadeautje|gedicht|gedichtje|"
    r"mijter|staf|stoomboot|amerigo|schoen|schoentje|pepernoot|pepernoten|5 december|vijf december|goedheiligman)\b",
    re.IGNORECASE,
)
DUTCH_WORDS = frozenset(
    [
        "de",
        "het",
        "een",
        "en",
        "van",
        "ik",
        "je",
        "jij",
        "u",
        "is",
        "dat",
        "die",
        "niet",
        "op",
        "te",
        "in",
        "met",
        "voor",
        "maar",
        "ook",
        "als",
        "dan",
        "nog",
        "wel",
        "zo",
        "er",
        "al",
        "was",
        "zijn",
        "wat",
        "heb",
        "hebt",
        "heeft",
        "dit",
        "mijn",
        "ze",
        "we",
        "wij",
        "zij",
        "hem",
        "haar",
        "naar",
        "om",
        "bij",
        "aan",
        "uit",
        "of",
        "nu",
        "toch",
        "veel",
        "echt",
        "even",
    ]
)
SIGN_OFF = re.compile(
    r"^(groet(en|jes)?|veel liefs|liefs|hartelijke groet(en)?|de )?\s*"
    r"((de )?sint\b.*(piet|pieten)?|sinterklaas( en (zwarte )?piet(en)?)?|(zwarte )?piet(en)?)[\s.!,]*$",
    re.IGNORECASE,
)
"""A last line that is only a signature ("Sint & Piet", "Groetjes, Sinterklaas"); not part of the verse."""


@dataclass(frozen=True)
class Verdict:
    """Outcome of the automatic checks for one candidate."""

    text: str
    """The poem as it enters the set: sign-off removed and, for forum posts, chat around it trimmed."""
    keep: bool
    reason: str | None
    """Why it was rejected; None when kept."""
    lines: int
    scheme: str | None = None
    """Best-fitting instructed scheme (AABB, ABAB, ABCB, AAAA)."""
    rhyme: float | None = None
    sign_off: str | None = None


def strip_sign_off(text: str) -> tuple[str, str | None]:
    """Remove a trailing signature line; returns the text and the removed line (if any)."""
    lines = text.rstrip().split("\n")
    if lines and len(lines[-1].split()) <= 6 and SIGN_OFF.match(lines[-1].strip()):
        return "\n".join(lines[:-1]).rstrip(), lines[-1].strip()
    return text, None


def poem_id(source_id: str, text: str) -> str:
    """Stable id from the source and the normalized words, so manual decisions survive a re-scrape."""
    return f"{source_id}-{hashlib.sha256(' '.join(words(text)).encode()).hexdigest()[:8]}"


def words(text: str) -> list[str]:
    """Lowercased words, apostrophes and accented letters included; digits and punctuation dropped."""
    return re.findall(r"[a-zà-ÿ']+", text.lower())


def dutch_share(text: str) -> float:
    """Share of words in `DUTCH_WORDS`, 0.0 to 1.0; 0.0 for text without words."""
    tokens = words(text)
    return sum(t in DUTCH_WORDS for t in tokens) / len(tokens) if tokens else 0.0


def best_scheme(lines: list[str]) -> tuple[str, float]:
    """The common scheme the poem follows best, with its rhyme score; ties go to the order of `SCHEMES` (AABB first)."""
    best = ("AABB", -1.0)
    for name, scoring in SCHEMES.items():
        score = score_scheme(lines, scoring).score
        if score > best[1]:
            best = (name, score)
    return best


def shingles(text: str) -> set[tuple[str, ...]]:
    """Overlapping runs of `SHINGLE` words; a text shorter than that gives one shorter run."""
    tokens = words(text)
    return {tuple(tokens[i : i + SHINGLE]) for i in range(max(1, len(tokens) - SHINGLE + 1))}


def jaccard(a: set, b: set) -> float:
    """Overlap of two sets, 0.0 to 1.0; 0.0 when either is empty."""
    return len(a & b) / len(a | b) if a and b else 0.0


def _rhymes(paragraph: str) -> bool:
    lines = poem_lines(paragraph, drop_salutation=False)
    return len(lines) >= 2 and best_scheme(lines)[1] >= MIN_RHYME


def trim_chat(text: str) -> str:
    """Drop non-rhyming paragraphs before and after the poem, such as forum chat.

    Examples: "Hier is mijn gedicht voor mijn zus:" or "Wat vinden jullie ervan?" around a poem in a forum post. A
    one-line salutation right before the first rhyming paragraph ("Beste Eelco,") is kept.
    """
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    rhyming = [i for i, p in enumerate(paragraphs) if _rhymes(p)]
    if not rhyming:
        return text
    start, end = rhyming[0], rhyming[-1]
    if start > 0 and len(paragraphs[start - 1].split("\n")) == 1 and poem_lines(paragraphs[start - 1]) == []:
        start -= 1
    return "\n\n".join(paragraphs[start : end + 1])


def judge(candidate: Candidate, cutoff: date, *, trim: bool = False) -> Verdict:
    """All checks except duplicates, which need the whole set (see `deduplicate`).

    Args:
        trim: cut non-rhyming chat around the poem first (for forum posts).
    """
    text, sign_off = strip_sign_off(trim_chat(candidate.text) if trim else candidate.text)
    lines = poem_lines(text)
    n = len(lines)

    def reject(reason: str, **kw) -> Verdict:
        return Verdict(text=text, keep=False, reason=reason, lines=n, sign_off=sign_off, **kw)

    if candidate.date is None:
        return reject("date unknown")
    if candidate.date >= cutoff:
        return reject(f"dated {candidate.date}, after cutoff")
    if TEMPLATE.search(text):
        return reject("template with blanks")
    if not MIN_LINES <= n <= MAX_LINES:
        return reject(f"{n} lines")
    if dutch_share(text) < MIN_DUTCH:
        return reject("not Dutch")
    if not GENRE.search(text) and not GENRE.search(candidate.title or ""):
        return reject("no Sinterklaas words")
    scheme, rhyme = best_scheme(lines)
    if rhyme < MIN_RHYME:
        return reject(f"rhyme {rhyme:.2f} ({scheme})", scheme=scheme, rhyme=rhyme)
    return Verdict(text=text, keep=True, reason=None, lines=n, scheme=scheme, rhyme=rhyme, sign_off=sign_off)


def deduplicate(items: Iterable[tuple[str, str, date | None]]) -> dict[str, str]:
    """Map each near-duplicate id to the id it duplicates. Items are (id, text, date); the earliest dated wins."""
    ordered = sorted(items, key=lambda item: (item[2] or date.max, item[0]))
    kept: list[tuple[str, set]] = []
    duplicates: dict[str, str] = {}
    for pid, text, _ in ordered:
        sh = shingles(text)
        original = next((kid for kid, ksh in kept if jaccard(sh, ksh) >= DUPLICATE_JACCARD), None)
        if original:
            duplicates[pid] = original
        else:
            kept.append((pid, sh))
    return duplicates
