"""Decide whether two Dutch verse lines rhyme.

The end of each line is converted to phonemes with espeak-ng (bundled through the `espeakng-loader` wheel, so
no system install is needed). The rime is everything from the rhyme vowel to the end of the line, across word
boundaries, so a phrase like "weet je" can rhyme with a single word like "Margreetje".

The rhyme vowel is the last stressed full vowel of the line. Stress on trailing clitics ("je", "het", ...) is
ignored, and when espeak marks no stress at all we fall back to the last full vowel. espeak sometimes stresses the
wrong syllable, mostly in names; to cope with that, two endings also count as a perfect rhyme when the rime of one
line matches the end of the other line and starts on a full vowel there.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cache, lru_cache

import espeakng_loader

N_WORDS = 3
"""Number of words at the end of a line that are phonemized together."""

CLITICS = frozenset({"je", "ie", "het", "'t", "t", "'m", "m", "'r", "r", "er", "ze", "we", "me", "de", "'k", "ik"})
"""Unstressed words that can trail the rhyme word ("weet je", "klopt het"); their stress marks are ignored."""

VOWEL_CHARS = frozenset("aɑeɛəiɪoɔuyʏøœɵʌʊɒæɐɜɘɤ")
SCHWA = "ə"
STRESS_MARKS = "ˈˌ"
SYMBOL_EQUIVALENTS = {"ɒ": "ɔ", "æ": "ɛ", "ʌ": "ɑ", "ɔː": "oː", "ɾ": "r"}
"""Symbols merged before comparing. ɒ, æ and ʌ are English vowels espeak emits for loanwords ("laptop"); ɔː is how
espeak sometimes writes "oo" before r ("voor" vs "door"); ɾ is a variant r. Diphthongs like ʌʊ are separate symbols
and are not affected."""


class RhymeKind(StrEnum):
    """How the ends of two lines rhyme."""

    PERFECT = "perfect"
    NEAR = "near"
    IDENTICAL = "identical"
    NONE = "none"

    @property
    def rhymes(self) -> bool:
        """Whether this kind counts as a rhyme; rhyming a word with itself does not."""
        return self in (RhymeKind.PERFECT, RhymeKind.NEAR)


@dataclass(frozen=True)
class Phone:
    """One phoneme from espeak's transcription, without its stress mark."""

    symbol: str
    stressed: bool
    word: int
    """Index into `LineEnding.words`, or -1 when espeak's word split didn't line up with ours."""

    @property
    def is_vowel(self) -> bool:
        """Judged by the first symbol, so diphthongs and long vowels count; includes schwa."""
        return self.symbol[0] in VOWEL_CHARS

    @property
    def is_full_vowel(self) -> bool:
        """A vowel other than schwa; preferred as the rhyme vowel."""
        return self.is_vowel and self.symbol != SCHWA


@dataclass(frozen=True)
class LineEnding:
    """The phonemized last `N_WORDS` words of a line, with its rhyme vowel located."""

    words: tuple[str, ...]
    phones: tuple[Phone, ...]
    rhyme_index: int | None
    """Index into `phones` of the rhyme vowel; None when the line has no vowel at all."""

    @property
    def rime(self) -> tuple[str, ...]:
        """Symbols from the rhyme vowel to the end of the line; empty when the line has no vowel."""
        if self.rhyme_index is None:
            return ()
        return tuple(p.symbol for p in self.phones[self.rhyme_index :])

    @property
    def symbols(self) -> tuple[str, ...]:
        """Symbols of the whole ending, without stress marks."""
        return tuple(p.symbol for p in self.phones)

    @property
    def rhyme_words(self) -> tuple[str, ...]:
        """The words from the one holding the rhyme vowel to the end of the line."""
        if self.rhyme_index is None:
            return self.words[-1:]
        word = self.phones[self.rhyme_index].word
        return self.words[word:] if word >= 0 else self.words[-1:]

    @property
    def ipa(self) -> str:
        """Readable transcription: stress marks, a space between words and the rime in brackets."""
        parts = []
        for i, p in enumerate(self.phones):
            if i and p.word != self.phones[i - 1].word:
                parts.append(" ")
            if i == self.rhyme_index:
                parts.append("[")
            parts.append(("ˈ" if p.stressed else "") + p.symbol)
        return "".join(parts) + ("]" if self.rhyme_index is not None else "")


@dataclass(frozen=True)
class RhymeResult:
    """How two lines rhyme, with both endings kept for inspection."""

    kind: RhymeKind
    a: LineEnding
    b: LineEnding
    stress_mismatch: bool = False
    """True when the lines only rhyme after shifting the rhyme vowel of one of them (likely an espeak stress error)."""

    @property
    def rhymes(self) -> bool:
        """Perfect or near rhyme."""
        return self.kind.rhymes


@cache
def _backend():
    # phonemizer reads these when the backend is created; point it at the bundled espeak-ng.
    os.environ.setdefault("PHONEMIZER_ESPEAK_LIBRARY", espeakng_loader.get_library_path())
    os.environ.setdefault("ESPEAK_DATA_PATH", espeakng_loader.get_data_path())
    from phonemizer.backend import EspeakBackend

    quiet = logging.getLogger("sintbench.phonemizer")
    quiet.setLevel(logging.ERROR)
    return EspeakBackend("nl", with_stress=True, language_switch="remove-flags", logger=quiet)


def _separator():
    from phonemizer.separator import Separator

    return Separator(phone=" ", word="|", syllable=None)


def normalize_words(line: str) -> list[str]:
    """Lowercase the line and split it into words, keeping elided forms like 't, 'm and z'n."""
    line = line.lower().replace("’", "'").replace("‘", "'")
    return [w for w in re.findall(r"[\w']+", line) if w.strip("'")]


def _parse(ipa: str, n_words: int) -> list[Phone]:
    ipa_words = [w.split() for w in ipa.strip().split("|")]
    ipa_words = [w for w in ipa_words if w]
    aligned = len(ipa_words) == n_words
    phones: list[Phone] = []
    for word_index, word in enumerate(ipa_words):
        for token in word:
            stressed = token[0] in STRESS_MARKS
            symbol = token.lstrip(STRESS_MARKS)
            if not symbol:
                continue
            symbol = SYMBOL_EQUIVALENTS.get(symbol, symbol)
            index = word_index if aligned else -1
            # Palatalized consonants (tʲ in "Margreetje") are a consonant followed by j for rhyme purposes.
            if symbol.endswith("ʲ"):
                phones.append(Phone(symbol[:-1], stressed, index))
                phones.append(Phone("j", False, index))
            else:
                phones.append(Phone(symbol, stressed, index))
    return _normalize_ee_before_r(phones)


def _normalize_ee_before_r(phones: list[Phone]) -> list[Phone]:
    """Unify "ee" before r to eː; espeak writes it as ɪː, ɪ or eː depending on context ("gireert", "gesubsidieerd").

    A real short i before r ("Kirsten") is rare in Dutch, so the occasional wrong merge is the cheaper error.
    """
    out = list(phones)
    for i, p in enumerate(out):
        before_r = i + 1 < len(out) and out[i + 1].symbol == "r"
        if p.symbol == "ɪː" or (p.symbol == "ɪ" and before_r):
            out[i] = Phone("eː", p.stressed, p.word)
    return out


def _rhyme_index(phones: list[Phone], words: tuple[str, ...]) -> int | None:
    trailing_clitics: set[int] = set()
    for i in range(len(words) - 1, 0, -1):
        if words[i] not in CLITICS:
            break
        trailing_clitics.add(i)

    vowels = [i for i, p in enumerate(phones) if p.is_vowel]
    full = [i for i in vowels if phones[i].is_full_vowel and phones[i].word not in trailing_clitics]
    stressed = [i for i in full if phones[i].stressed]
    for candidates in (stressed, full, vowels):
        if candidates:
            return candidates[-1]
    return None


@lru_cache(maxsize=65536)
def phonemize_words(words: tuple[str, ...]) -> tuple[Phone, ...]:
    """Phonemize normalized words as one phrase; `Phone.word` indexes into `words`."""
    if not words:
        return ()
    ipa = _backend().phonemize([" ".join(words)], separator=_separator(), strip=True)[0]
    return tuple(_parse(ipa, len(words)))


@lru_cache(maxsize=65536)
def line_ending(line: str) -> LineEnding:
    """Phonemize the end of a line and locate its rhyme vowel."""
    words = tuple(normalize_words(line)[-N_WORDS:])
    phones = phonemize_words(words)
    return LineEnding(words=words, phones=phones, rhyme_index=_rhyme_index(list(phones), words))


def _edit_distance(a: tuple[str, ...], b: tuple[str, ...]) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def _suffix_match(rime: tuple[str, ...], other: LineEnding) -> bool:
    """Whether `rime` matches the end of `other`, starting on a full vowel there."""
    n = len(rime)
    if not n or n > len(other.phones) or other.symbols[-n:] != rime:
        return False
    return other.phones[-n].is_full_vowel


def rhymes(a: str, b: str) -> RhymeResult:
    """Classify how the ends of two lines rhyme."""
    ea, eb = line_ending(a), line_ending(b)
    ra, rb = ea.rime, eb.rime
    if not ra or not rb:
        return RhymeResult(RhymeKind.NONE, ea, eb)
    if ea.rhyme_words == eb.rhyme_words:
        return RhymeResult(RhymeKind.IDENTICAL, ea, eb)
    if ra == rb:
        return RhymeResult(RhymeKind.PERFECT, ea, eb)
    if _suffix_match(ra, eb) or _suffix_match(rb, ea):
        return RhymeResult(RhymeKind.PERFECT, ea, eb, stress_mismatch=True)
    if ra[0] == rb[0] and _edit_distance(ra[1:], rb[1:]) <= 1:
        return RhymeResult(RhymeKind.NEAR, ea, eb)
    return RhymeResult(RhymeKind.NONE, ea, eb)
