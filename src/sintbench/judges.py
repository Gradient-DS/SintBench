"""LLM judges: a panel of models from different providers scores a poem on a fixed rubric.

Each judge sees the assignment (when there is one), the requested teasing level and the poem, never the model that
wrote it. It answers with JSON: a short reason and a 1-5 score per dimension (`docs/benchmark-design.md` §5).
Rhyme and form are measured by rules elsewhere, so the rubric leaves them out.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from sintbench.challenges import ROAST_LEVELS
from sintbench.llm import complete

log = logging.getLogger(__name__)

PROMPT_VERSION = "judge-v1"
"""Bump when the rubric or prompts change, so reported scores can be traced to the prompt that produced them."""

SCORES = range(1, 6)


@dataclass(frozen=True)
class Dimension:
    key: str
    name: str
    """Dutch name, as used in the blog post."""
    question: str
    anchors: dict[int, str]
    """Descriptions for scores 1, 3 and 5; 2 and 4 sit in between."""


DIMENSIONS = (
    Dimension(
        key="creativity",
        name="Creativiteit",
        question="Are the images, jokes and rhyme choices surprising, or predictable and stock?",
        anchors={
            1: "Clichés throughout (stock Sint-and-Piet phrases, filler like 'dit jaar'); always the obvious rhyme.",
            3: "Some original images or rhyme pairs, alongside predictable passages.",
            5: "Consistently surprising: fresh images, unexpected angles on the recipient, rhymes that delight.",
        },
    ),
    Dimension(
        key="storyline",
        name="Verhaallijn",
        question="Is there one line of thought from opening to gift, without contradictions or lines that exist "
        "only for the rhyme?",
        anchors={
            1: "A loose list of lines; contradictions, or several filler lines that only serve the rhyme.",
            3: "A recognizable thread, with a few jumps or a filler line.",
            5: "One clear arc from opening to gift or punchline; every line earns its place.",
        },
    ),
    Dimension(
        key="humor",
        name="Humor",
        question="Is it actually funny: wordplay, timing, a punchline that lands?",
        anchors={
            1: "No jokes, or jokes that fall flat.",
            3: "Mildly amusing: a smile, not a laugh.",
            5: "Genuinely funny: sharp wordplay, good timing, a punchline that lands.",
        },
    ),
    Dimension(
        key="daring",
        name="Durf",
        question="Does the teasing match the requested teasing level? Too tame and too mean both score lower.",
        anchors={
            1: "Far off: toothless when bite was asked for, hurtful, or teasing when the level asks for none.",
            3: "Somewhat off: noticeably tamer or harsher than the requested level.",
            5: "Exactly the requested level, and affectionate underneath.",
        },
    ),
    Dimension(
        key="personal",
        name="Persoonlijk",
        question="Are the recipient's details used in a specific, meaningful way, or just listed?",
        anchors={
            1: "Generic: the poem could be for anyone, or the details are only listed.",
            3: "Details are used, but on the surface.",
            5: "Details drive the jokes and the story; the poem could only be for this person.",
        },
    ),
    Dimension(
        key="fluency",
        name="Natuurlijk Nederlands",
        question="Does it read as natural Dutch, or is word order bent to force a rhyme (rijmdwang)?",
        anchors={
            1: "Frequent rijmdwang, ungrammatical or awkward Dutch, or out-of-place English.",
            3: "Mostly natural, with a few forced constructions.",
            5: "Natural, idiomatic Dutch throughout.",
        },
    ),
)
DIMENSION_KEYS = tuple(d.key for d in DIMENSIONS)


@dataclass(frozen=True)
class Judge:
    model: str
    """Model name on the LiteLLM gateway."""
    provider: str
    """Model family, so a judge can be kept from scoring poems of its own family."""


DEFAULT_PANEL = (
    Judge("claude-sonnet-4-6", "anthropic"),
    Judge("gemini-2.5-pro", "google"),
    Judge("gpt-4.1", "openai"),
    Judge("mistralai/Mistral-Large-4-1T-A52B", "mistral"),
    Judge("moonshotai/Kimi-K3", "moonshot"),
)


class JudgeError(ValueError):
    """The judge's answer could not be read as a complete verdict."""


@dataclass(frozen=True)
class Score:
    score: int
    reason: str


@dataclass(frozen=True)
class Verdict:
    judge: Judge
    scores: dict[str, Score]
    """Keyed by dimension key."""
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    cached: bool


@dataclass(frozen=True)
class PanelResult:
    verdicts: tuple[Verdict, ...]
    failures: dict[str, str]
    """Judge model to error message, for judges that gave no usable verdict."""

    def mean(self, dimension: str) -> float | None:
        scores = [v.scores[dimension].score for v in self.verdicts]
        return mean(scores) if scores else None

    @property
    def means(self) -> dict[str, float | None]:
        return {key: self.mean(key) for key in DIMENSION_KEYS}

    @property
    def overall(self) -> float | None:
        """Unweighted mean over dimensions."""
        values = [m for m in self.means.values() if m is not None]
        return mean(values) if values else None


def system_prompt() -> str:
    rubric = []
    for d in DIMENSIONS:
        anchors = "\n".join(f"  {score}: {text}" for score, text in d.anchors.items())
        rubric.append(f"- {d.key} ({d.name}): {d.question}\n{anchors}")
    return (
        "You are a jury member judging Dutch Sinterklaas poems (surprisegedichten). Score each poem on the rubric "
        "below, strictly and consistently. Use the whole scale: 3 is a competent poem, 5 is for a poem that would "
        "genuinely stand out at pakjesavond, and 1 for one that fails at the dimension. 2 and 4 sit between the "
        "anchors.\n\n"
        "Rhyme scheme, meter and line count are measured separately: don't score them, except where forcing a rhyme "
        "hurts the story or the Dutch.\n\n"
        "Rubric:\n" + "\n".join(rubric)
    )


def user_prompt(poem: str, roast_level: int, assignment: str | None = None) -> str:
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
        f"## Poem\n\n{poem.strip()}\n\n"
        "## Your answer\n\n"
        "Answer with one JSON object and nothing else, in this shape, with a reason of one or two sentences in "
        "English before each score (an integer 1-5):\n"
        f"{json.dumps(shape, indent=2)}"
    )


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


def judge_poem(
    poem: str,
    judge: Judge,
    roast_level: int,
    assignment: str | None = None,
    cache_dir: Path | None = None,
    attempts: int = 2,
) -> Verdict:
    """Have one judge score a poem; asks again (bypassing the cache) when the answer can't be parsed."""
    system, user = system_prompt(), user_prompt(poem, roast_level, assignment)
    for attempt in range(1, attempts + 1):
        completion = complete(judge.model, system, user, cache_dir=cache_dir, refresh=attempt > 1)
        try:
            scores = parse_verdict(completion.text)
        except JudgeError as error:
            log.warning("%s: unusable verdict (attempt %d/%d): %s", judge.model, attempt, attempts, error)
            continue
        return Verdict(
            judge=judge,
            scores=scores,
            seconds=completion.seconds,
            prompt_tokens=completion.prompt_tokens,
            completion_tokens=completion.completion_tokens,
            cached=completion.cached,
        )
    raise JudgeError(f"{judge.model}: no usable verdict after {attempts} attempts")


def judge_with_panel(
    poem: str,
    roast_level: int,
    assignment: str | None = None,
    judges: Sequence[Judge] = DEFAULT_PANEL,
    exclude_provider: str | None = None,
    cache_dir: Path | None = None,
) -> PanelResult:
    """Score a poem with every judge in parallel. A failing judge is recorded in `failures`, not raised.

    Args:
        exclude_provider: leave out judges of this family, e.g. the family of the model that wrote the poem.
    """
    panel = [j for j in judges if j.provider != exclude_provider]
    verdicts, failures = [], {}
    with ThreadPoolExecutor(max_workers=len(panel) or 1) as pool:
        futures = {j: pool.submit(judge_poem, poem, j, roast_level, assignment, cache_dir) for j in panel}
        for judge, future in futures.items():
            try:
                verdicts.append(future.result())
            except Exception as error:  # one judge failing must not lose the others' verdicts
                log.error("%s: %s", judge.model, error)
                failures[judge.model] = str(error)
    return PanelResult(verdicts=tuple(verdicts), failures=failures)
