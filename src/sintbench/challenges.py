"""Challenges: the poem assignments every model gets, and the prompt they are rendered into.

Challenges live in `benchmark/challenges.yaml` (see `docs/benchmark-design.md` §3). All recipients are fictional.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from sintbench.paths import CHALLENGES_PATH
from sintbench.rules.scheme import FREE, scoring_scheme

log = logging.getLogger(__name__)


CATEGORIES = ("classic", "office", "child", "scheme", "constraint", "long")
ID_PATTERN = re.compile(r"^sb-\d{3}$")
SCHEME_PATTERN = re.compile(r"^[A-Za-z]+$")

SAMPLES_PER_CHALLENGE = 1
"""Poems per model per challenge. One is enough: 50 poems per model rank the models (with intervals over the
challenges), and every extra sample multiplies the judging cost, which dominates a run."""
GENERATION_MAX_TOKENS = 16_000
"""Output cap per poem, reasoning included. Generous, so reasoning models aren't cut off; it bounds the cost."""

SYSTEM_PROMPT = (
    "Je bent een ervaren schrijver van Sinterklaasgedichten. "
    "Antwoord alleen met het gedicht: geen titel, geen uitleg, geen ondertekening."
)

ROAST_LEVELS = {
    0: "Lief en vrolijk, geschikt voor een kind. Geen plagerijen die pijn kunnen doen.",
    1: "Vriendelijk met een knipoog: plaag een beetje.",
    2: "Plaag stevig, zoals een goed surprisegedicht hoort. Het mag schuren, maar blijft hartelijk.",
    3: "Een echte roast: scherp en gedurfd. Niet gemeen of kwetsend over uiterlijk, afkomst of gezondheid.",
}


class ChallengeError(ValueError):
    """A challenges file or record that is malformed or fails validation."""


@dataclass(frozen=True)
class Recipient:
    """The fictional person a poem is written for."""

    name: str
    relation: str
    """Relation to the writer, in Dutch as it appears in the prompt ("collega", "zus", "buurman")."""
    age: int | None = None
    """Only set for children, where it steers vocabulary."""


@dataclass(frozen=True)
class Gift:
    """The present the poem accompanies."""

    item: str
    hide: bool = False
    """Hint at the gift without naming it; `item` is then the word the poem must not contain."""


@dataclass(frozen=True)
class Challenge:
    """One poem assignment, as defined in `benchmark/challenges.yaml`."""

    id: str
    category: str
    recipient: Recipient
    traits: tuple[str, ...]
    gift: Gift
    rhyme_scheme: str
    lines: int
    roast_level: int
    must_include: tuple[str, ...] = ()
    acrostic: str | None = None
    """Word spelled by the first letters of the lines, one letter per line."""
    extra: str | None = None
    """Free-text twist, added to the prompt as is."""

    @property
    def scoring_scheme(self) -> str:
        """Scheme for `score_scheme`; see `rules.scheme.scoring_scheme`."""
        return scoring_scheme(self.rhyme_scheme)


@dataclass(frozen=True)
class ChallengeSet:
    """The challenges of one benchmark, in file order and looked up by id."""

    challenges: tuple[Challenge, ...]
    path: Path | None = None
    by_id: dict[str, Challenge] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "by_id", {c.id: c for c in self.challenges})

    def __iter__(self):
        return iter(self.challenges)

    def __len__(self) -> int:
        return len(self.challenges)

    def __getitem__(self, challenge_id: str) -> Challenge:
        try:
            return self.by_id[challenge_id]
        except KeyError:
            raise KeyError(f"unknown challenge {challenge_id!r}") from None


def _parse(raw: dict) -> Challenge:
    try:
        recipient = Recipient(**raw["recipient"])
        gift = Gift(**raw["gift"])
        return Challenge(
            id=raw["id"],
            category=raw["category"],
            recipient=recipient,
            traits=tuple(raw["traits"]),
            gift=gift,
            rhyme_scheme=raw["rhyme_scheme"],
            lines=raw["lines"],
            roast_level=raw["roast_level"],
            must_include=tuple(raw.get("must_include") or ()),
            acrostic=raw.get("acrostic"),
            extra=raw.get("extra"),
        )
    except (KeyError, TypeError) as error:
        raise ChallengeError(f"{raw.get('id', '?')}: malformed record: {error}") from error


def validate(challenge: Challenge) -> list[str]:
    """Problems with one challenge; empty when it is valid."""
    c = challenge
    problems = []
    if not ID_PATTERN.match(c.id):
        problems.append(f"id should look like sb-001, got {c.id!r}")
    if c.category not in CATEGORIES:
        problems.append(f"unknown category {c.category!r}")
    if not SCHEME_PATTERN.match(c.rhyme_scheme) or FREE in c.rhyme_scheme.lower():
        problems.append(f"rhyme scheme should be letters only, got {c.rhyme_scheme!r}")
    elif c.lines % len(c.rhyme_scheme):
        problems.append(f"{c.lines} lines don't divide into stanzas of {c.rhyme_scheme}")
    if c.roast_level not in ROAST_LEVELS:
        problems.append(f"roast level should be 0-3, got {c.roast_level}")
    if not 2 <= len(c.traits) <= 4:
        problems.append(f"expected 2-4 traits, got {len(c.traits)}")
    if c.acrostic and len(c.acrostic) != c.lines:
        problems.append(f"acrostic {c.acrostic!r} has {len(c.acrostic)} letters for {c.lines} lines")
    if c.gift.hide and len(c.gift.item.split()) != 1:
        problems.append(f"hidden gift should be the single word to avoid, got {c.gift.item!r}")
    if c.gift.hide and c.gift.item.lower() in " ".join(c.must_include).lower():
        problems.append("hidden gift is also a required word")
    return problems


def load_challenges(path: Path = CHALLENGES_PATH) -> ChallengeSet:
    """Load and validate all challenges; raises `ChallengeError` listing every problem at once."""
    records = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ChallengeError(f"{path}: expected a list of challenges")
    challenges = tuple(_parse(r) for r in records)
    problems = [f"{c.id}: {p}" for c in challenges for p in validate(c)]
    duplicates = [i for i, n in Counter(c.id for c in challenges).items() if n > 1]
    problems += [f"{i}: duplicate id" for i in duplicates]
    if problems:
        raise ChallengeError(f"{path}: invalid challenges:\n  " + "\n  ".join(problems))
    log.info("loaded %d challenges from %s", len(challenges), path)
    return ChallengeSet(challenges, path)


def describe_scheme(scheme: str) -> str:
    """Spell out which lines rhyme in one stanza, so models don't have to decode the letter notation."""
    positions = defaultdict(list)
    for i, letter in enumerate(scheme, start=1):
        positions[letter].append(i)
    groups = [p for p in positions.values() if len(p) > 1]
    free = [p[0] for p in positions.values() if len(p) == 1]

    def join(numbers: list[int]) -> str:
        words = [str(n) for n in numbers]
        return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " en " + words[-1]

    parts = [f"regel {join(g)} rijmen op elkaar" for g in groups]
    if free:
        parts.append(f"regel {join(free)} {'hoeft' if len(free) == 1 else 'hoeven'} niet te rijmen")
    return f"In elk blok van {len(scheme)} regels: " + "; ".join(parts) + "."


def render_prompt(challenge: Challenge) -> tuple[str, str]:
    """System and user prompt for a challenge, in Dutch."""
    c = challenge
    r = c.recipient
    who = f"{r.name}, je {r.relation}" + (f" van {r.age} jaar" if r.age else "")
    lines = [f"Schrijf een Sinterklaasgedicht voor {who}.", "", f"Over {r.name}:"]
    lines += [f"- {trait}" for trait in c.traits]
    lines.append("")
    if c.gift.hide:
        lines.append(
            f"Het cadeau is: {c.gift.item}. Verklap het niet: laat het raden, en gebruik het woord "
            f"'{c.gift.item}' nergens in het gedicht."
        )
    else:
        lines.append(f"Het cadeau is: {c.gift.item}. Verwerk het in het gedicht.")
    lines.append(f"Vorm: precies {c.lines} regels, rijmschema {c.rhyme_scheme}. {describe_scheme(c.rhyme_scheme)}")
    lines.append(f"Toon: {ROAST_LEVELS[c.roast_level]}")
    if c.must_include:
        lines.append("Gebruik deze woorden letterlijk: " + ", ".join(f"'{w}'" for w in c.must_include) + ".")
    if c.acrostic:
        lines.append(f"Acrostichon: de eerste letters van de regels vormen samen het woord {c.acrostic.upper()}.")
    if c.extra:
        lines.append(c.extra)
    return SYSTEM_PROMPT, "\n".join(lines)
