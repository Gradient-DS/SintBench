"""Final score per poem: weighted mean of rhyme, length balance and judge panel, on 0-100."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean

from sintbench.judges import DIMENSION_KEYS, PanelResult
from sintbench.rules import RuleScores

WEIGHTS = {"rhyme": 0.30, "length": 0.10, "judges": 0.60}
"""Rhyme is the craft the genre is judged on first, so it gets a large share; the judges cover everything else."""


OFFSET_ROUNDS = 50
"""Passes of the alternating fit in `judge_offsets`; it settles within a few when panels are nearly complete."""

type JudgeOffsets = Mapping[str, Mapping[str, float]]
"""Judge name to its offset per dimension, in points on the 1-5 scale; positive means lenient."""


def judge_scale(score: float) -> float:
    """Map a 1-5 judge score to 0-1; a centred score just outside 1-5 is clamped."""
    return min(1.0, max(0.0, (score - 1) / 4))


def judge_offsets(panels: Sequence[PanelResult]) -> dict[str, dict[str, float]]:
    """How lenient or harsh each judge is per dimension, estimated over all poems of a run.

    Judges differ in how they use the scale, and a judge sits out poems from its own family, so a raw panel mean
    depends on which judges were on the panel. This fits score = poem quality + judge offset for every dimension
    (offsets sum to zero over the judges), which keeps a poem's score comparable whoever judged it.
    """
    judges = sorted({v.judge.name for panel in panels for v in panel.verdicts})
    offsets = {judge: dict.fromkeys(DIMENSION_KEYS, 0.0) for judge in judges}
    for key in DIMENSION_KEYS:
        scores = [{v.judge.name: v.scores[key].score for v in panel.verdicts} for panel in panels]
        scores = [s for s in scores if s]
        offset = dict.fromkeys(judges, 0.0)
        for _ in range(OFFSET_ROUNDS):
            quality = [mean(score - offset[judge] for judge, score in s.items()) for s in scores]
            for judge in judges:
                residuals = [s[judge] - q for s, q in zip(scores, quality, strict=True) if judge in s]
                offset[judge] = mean(residuals) if residuals else 0.0
            shift = mean(offset.values()) if offset else 0.0
            offset = {judge: value - shift for judge, value in offset.items()}
        for judge in judges:
            offsets[judge][key] = offset[judge]
    return offsets


def centred_mean(panel: PanelResult, dimension: str, offsets: JudgeOffsets | None = None) -> float | None:
    """Panel mean on one dimension with each judge's offset taken off; None without a usable verdict."""
    offsets = offsets or {}
    scores = [v.scores[dimension].score - offsets.get(v.judge.name, {}).get(dimension, 0.0) for v in panel.verdicts]
    return mean(scores) if scores else None


@dataclass(frozen=True)
class FinalScore:
    """A poem's score parts, each on the 0-1 scale."""

    rhyme: float
    length: float
    judges: float | None
    """Judge-centred when offsets were given; None when no judge gave a usable verdict."""
    dimensions: dict[str, float]
    """Panel mean per judge dimension, on the 0-1 scale."""
    judges_raw: float | None = None
    """The panel mean as the judges gave it, without centring."""

    @property
    def total(self) -> float | None:
        """Weighted mean on 0-100; None without judges, since a rhyme-only score isn't comparable."""
        if self.judges is None:
            return None
        parts = {"rhyme": self.rhyme, "length": self.length, "judges": self.judges}
        return 100 * sum(WEIGHTS[k] * v for k, v in parts.items()) / sum(WEIGHTS.values())


def final_score(rules: RuleScores, panel: PanelResult, offsets: JudgeOffsets | None = None) -> FinalScore:
    """Combine a poem's rule scores and panel verdicts; dimensions no judge scored are left out.

    Args:
        offsets: from `judge_offsets` over the whole run; None uses the panel means as they are.
    """
    means = {key: m for key in DIMENSION_KEYS if (m := centred_mean(panel, key, offsets)) is not None}
    raw = panel.overall
    return FinalScore(
        rhyme=rules.rhyme.score,
        length=rules.length.score,
        judges=judge_scale(mean(means.values())) if means else None,
        dimensions={key: judge_scale(m) for key, m in means.items()},
        judges_raw=judge_scale(raw) if raw is not None else None,
    )
