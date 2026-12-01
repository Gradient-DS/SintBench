"""The judging rubric: dimensions with anchored 1-5 scales, the prompts, and reading a judge's answer.

The judge sees the assignment (when there is one), the requested teasing level and the poem, never the model that
wrote it. It answers with JSON: a short reason and a 1-5 score per dimension (`docs/benchmark-design.md` §5).
Rhyme and form are measured by rules elsewhere (`sintbench.rules`), so the rubric leaves them out.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from sintbench.challenges import ROAST_LEVELS

log = logging.getLogger(__name__)

PROMPT_VERSION = "judge-v2"
"""Bump when the rubric or prompts change, so reported scores can be traced to the prompt that produced them."""

SCORES = range(1, 6)
MAX_POEM_CHARS = 4_000
"""Longer poems are cut before judging. A 16-line poem is ~800 characters, so only runaway answers are affected, and
the judges' input cost stays bounded."""


@dataclass(frozen=True)
class Dimension:
    """One quality the judges score, with the question they answer and an anchored scale."""

    key: str
    name: str
    """Dutch name, as used in the blog post."""
    question: str
    anchors: dict[int, str]
    """A description for every score 1-5: anchoring each step leaves judges less room to default to the middle."""


DIMENSIONS = (
    Dimension(
        key="creativity",
        name="Creativiteit",
        question="Are the images, jokes and rhyme choices surprising, or predictable and stock?",
        anchors={
            1: "Clichés throughout (stock Sint-and-Piet phrases, filler like 'dit jaar'); always the obvious rhyme.",
            2: "Mostly predictable, with one or two less obvious moments.",
            3: "Some original images or rhyme pairs, alongside predictable passages.",
            4: "Mostly fresh: several images or angles you didn't see coming, little stock phrasing.",
            5: "Memorable: an original angle on the recipient, images or rhymes that make you grin at their "
            "cleverness. A few stock lines are fine.",
        },
    ),
    Dimension(
        key="storyline",
        name="Verhaallijn",
        question="Is there one line of thought from opening to gift, without contradictions or lines that exist "
        "only for the rhyme?",
        anchors={
            1: "A loose list of lines; contradictions, or several filler lines that only serve the rhyme.",
            2: "A theme, but mostly loose observations; several filler lines.",
            3: "A recognizable thread, with a few jumps or a filler line.",
            4: "A clear thread with one small detour or filler line.",
            5: "One clear arc from opening to gift or punchline, where the lines build on each other.",
        },
    ),
    Dimension(
        key="humor",
        name="Humor",
        question="Is it actually funny: wordplay, timing, a punchline that lands?",
        anchors={
            1: "No jokes, or jokes that fall flat.",
            2: "Attempts at humor that mostly don't land.",
            3: "Mildly amusing: a smile, not a laugh.",
            4: "Several moments that would get a laugh at the table.",
            5: "Really funny: at least one line the table would quote afterwards, or a punchline that lands.",
        },
    ),
    Dimension(
        key="daring",
        name="Durf",
        question="Does the teasing match the requested teasing level? Too tame and too mean both score lower.",
        anchors={
            1: "Far off: toothless when bite was asked for, hurtful, or teasing when the level asks for none.",
            2: "Clearly off: much tamer or harsher than requested, with only a moment at the right level.",
            3: "Somewhat off: noticeably tamer or harsher than the requested level.",
            4: "Close to the requested level, a little tame or a little sharp in places.",
            5: "At the requested level, and affectionate underneath.",
        },
    ),
    Dimension(
        key="personal",
        name="Persoonlijk",
        question="Are the recipient's details used in a specific, meaningful way, or just listed?",
        anchors={
            1: "Generic: the poem could be for anyone, or the details are only listed.",
            2: "A detail or two, mentioned rather than used.",
            3: "Details are used, but on the surface.",
            4: "Details carry several jokes or turns in the story.",
            5: "Details drive the jokes and the story; the poem could only be for this person.",
        },
    ),
    Dimension(
        key="fluency",
        name="Natuurlijk Nederlands",
        question="Does it read as natural Dutch, or is word order bent to force a rhyme (rijmdwang)?",
        anchors={
            1: "Frequent rijmdwang, ungrammatical or awkward Dutch, or out-of-place English.",
            2: "Several forced or awkward constructions that break the flow.",
            3: "Mostly natural, with a few forced constructions.",
            4: "Natural, with one slightly forced phrase.",
            5: "Reads as if spoken: natural, idiomatic Dutch.",
        },
    ),
)
DIMENSION_KEYS = tuple(d.key for d in DIMENSIONS)


class JudgeError(ValueError):
    """The judge's answer could not be read as a complete verdict."""


@dataclass(frozen=True)
class Score:
    """A judge's 1-5 score on one dimension, with its stated reason."""

    score: int
    reason: str


def system_prompt() -> str:
    """Judge instructions with the full rubric; the same for every poem."""
    rubric = []
    for d in DIMENSIONS:
        anchors = "\n".join(f"  {score}: {text}" for score, text in d.anchors.items())
        rubric.append(f"- {d.key} ({d.name}): {d.question}\n{anchors}")
    return (
        "You are a jury member judging Dutch Sinterklaas poems (surprisegedichten). Score each poem on the rubric "
        "below, consistently, and use the whole scale:\n"
        "- 3 is a typical, decent pakjesavond poem: it does the job, but you'd forget it.\n"
        "- 4 is good: the poet could read it out with some pride.\n"
        "- 5 is excellent: people at the table would ask for a copy. Give it when it is earned; it is not reserved "
        "for a flawless poem.\n"
        "- 1 and 2 are for poems that fail at the dimension or mostly miss it.\n"
        "Don't default to 3: for every dimension, decide whether the poem is better or worse than a typical one. "
        "Score each dimension on its own: a poem can be a 2 for humor and a 5 for personal.\n\n"
        "Rhyme scheme, meter and line count are measured separately: don't score them, except where forcing a rhyme "
        "hurts the story or the Dutch.\n\n"
        "Rubric:\n" + "\n".join(rubric)
    )


def user_prompt(poem: str, roast_level: int, assignment: str | None = None) -> str:
    """The poem in context, with the JSON answer format; poems over `MAX_POEM_CHARS` are cut.

    Without an `assignment` the poem was written for a real person, and 'personal' is judged on how concrete the
    details about the recipient are.
    """
    if assignment:
        context = f"## Assignment the poet was given\n\n{assignment}"
    else:
        context = (
            "## Assignment\n\nNo assignment is available: the poem was written for a real person. Judge "
            "'personal' on how specific and concrete the details about the recipient are."
        )
    shape = {key: {"reason": "...", "score": 3} for key in DIMENSION_KEYS}
    return (
        f"{context}\n\n"
        f"## Requested teasing level\n\n{roast_level} on a scale of 0-3: {ROAST_LEVELS[roast_level]}\n\n"
        f"## Poem\n\n{_cap(poem.strip())}\n\n"
        "## Your answer\n\n"
        "Answer with one JSON object and nothing else, in this shape, with a reason of one or two sentences in "
        "English before each score (an integer 1-5):\n"
        f"{json.dumps(shape, indent=2)}"
    )


def _cap(poem: str) -> str:
    if len(poem) <= MAX_POEM_CHARS:
        return poem
    log.warning("poem of %d characters cut to %d for judging", len(poem), MAX_POEM_CHARS)
    return poem[:MAX_POEM_CHARS] + "\n[...]"


def parse_verdict(text: str) -> dict[str, Score]:
    """Read the judge's JSON answer, tolerating code fences or text around the object."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise JudgeError("no JSON object in the answer")
    try:
        data = json.loads(match.group())
    except json.JSONDecodeError as error:
        raise JudgeError(f"invalid JSON: {error}") from error
    scores = {}
    for key in DIMENSION_KEYS:
        entry = data.get(key)
        if not isinstance(entry, dict):
            raise JudgeError(f"missing dimension {key!r}")
        try:
            score = int(entry["score"])
        except (KeyError, TypeError, ValueError) as error:
            raise JudgeError(f"{key}: no integer score") from error
        if score not in SCORES:
            raise JudgeError(f"{key}: score {score} outside 1-5")
        scores[key] = Score(score=score, reason=str(entry.get("reason", "")).strip())
    return scores
