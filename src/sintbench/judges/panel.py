"""Running the judge panel: models from different providers each score a poem on the rubric, concurrently."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from sintbench.judges.rubric import (
    DIMENSION_KEYS,
    JudgeError,
    Score,
    parse_verdict,
    system_prompt,
    user_prompt,
)
from sintbench.llm import complete, map_concurrently
from sintbench.models import Model, load_lineup

log = logging.getLogger(__name__)

MAX_TOKENS = 4_000
"""Default output cap per verdict, reasoning included; it bounds the cost. Most judges use under 1.5k tokens. Judges
that think at length (up to ~9k tokens) get their own cap in `benchmark/models.yaml`."""
ATTEMPTS = 3
"""An unusable answer is asked again, up to twice: GLM-5.3 now and then answers empty twice in a row."""


def default_panel() -> tuple[Model, ...]:
    """The judges from `benchmark/models.yaml`."""
    return load_lineup().judges


def judge_max_tokens(judge: Model) -> int:
    """The judge's own cap from `benchmark/models.yaml`, else `MAX_TOKENS`."""
    return judge.max_tokens or MAX_TOKENS


@dataclass(frozen=True)
class PoemToJudge:
    """A poem with the context the panel needs to judge it."""

    text: str
    roast_level: int
    """Requested teasing level, 0-3."""
    assignment: str | None = None
    """The prompt the poet got; None for poems written outside the benchmark."""
    author_provider: str | None = None
    """Family of the model that wrote the poem; judges of that family sit this one out."""


@dataclass(frozen=True)
class Verdict:
    """One judge's scores for one poem, with the call's usage."""

    judge: Model
    scores: dict[str, Score]
    """Keyed by dimension key."""
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    cached: bool


@dataclass(frozen=True)
class PanelResult:
    """The panel's verdicts on one poem, and the judges that gave none."""

    verdicts: tuple[Verdict, ...]
    failures: dict[str, str]
    """Judge model to error message, for judges that gave no usable verdict."""

    def mean(self, dimension: str) -> float | None:
        """Mean 1-5 score over the verdicts; None when no judge gave a usable verdict."""
        scores = [v.scores[dimension].score for v in self.verdicts]
        return mean(scores) if scores else None

    @property
    def means(self) -> dict[str, float | None]:
        """`mean` for every dimension, keyed by dimension key."""
        return {key: self.mean(key) for key in DIMENSION_KEYS}

    @property
    def overall(self) -> float | None:
        """Unweighted mean over dimensions."""
        values = [m for m in self.means.values() if m is not None]
        return mean(values) if values else None


def judge_poem(
    poem: PoemToJudge,
    judge: Model,
    cache_dir: Path | None = None,
    attempts: int = ATTEMPTS,
) -> Verdict:
    """Have one judge score a poem; asks again (bypassing the cache) when the answer can't be parsed."""
    system, user = system_prompt(), user_prompt(poem.text, poem.roast_level, poem.assignment)
    for attempt in range(1, attempts + 1):
        completion = complete(
            judge.name, system, user, max_tokens=judge_max_tokens(judge), cache_dir=cache_dir, refresh=attempt > 1
        )
        try:
            scores = parse_verdict(completion.text)
        except JudgeError as error:
            log.warning("%s: unusable verdict (attempt %d/%d): %s", judge.name, attempt, attempts, error)
            continue
        return Verdict(
            judge=judge,
            scores=scores,
            seconds=completion.seconds,
            prompt_tokens=completion.prompt_tokens,
            completion_tokens=completion.completion_tokens,
            cached=completion.cached,
        )
    raise JudgeError(f"{judge.name}: no usable verdict after {attempts} attempts")


def judge_poems(
    poems: Sequence[PoemToJudge],
    judges: Sequence[Model] | None = None,
    cache_dir: Path | None = None,
) -> list[PanelResult]:
    """Score every poem with every judge, all calls running concurrently. Returns one result per poem, in order.

    A failing judge is recorded in that poem's `failures` instead of raising, so it doesn't lose the other verdicts.
    """
    judges = default_panel() if judges is None else judges
    tasks = [(i, judge) for i, poem in enumerate(poems) for judge in judges if judge.provider != poem.author_provider]
    outcomes = map_concurrently(lambda task: judge_poem(poems[task[0]], task[1], cache_dir), tasks)

    verdicts: list[list[Verdict]] = [[] for _ in poems]
    failures: list[dict[str, str]] = [{} for _ in poems]
    for (i, judge), outcome in zip(tasks, outcomes, strict=True):
        if isinstance(outcome, Exception):
            log.error("%s: %s", judge.name, outcome)
            failures[i][judge.name] = str(outcome)
        else:
            verdicts[i].append(outcome)
    return [PanelResult(tuple(v), f) for v, f in zip(verdicts, failures, strict=True)]
