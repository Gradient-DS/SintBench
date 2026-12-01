"""One final score per poem, combining the rule-based scores with the judge panel.

Every part is first put on a 0-1 scale: rhyme and length balance already are; the judges' overall mean (1-5) maps
linearly, so 1 becomes 0 and 5 becomes 1. The final score is a weighted mean of the parts, shown as 0-100.
"""

from __future__ import annotations

from dataclasses import dataclass

from sintbench.judges import DIMENSIONS, PanelResult
from sintbench.rules import RuleScores

WEIGHTS = {"rhyme": 0.30, "length": 0.10, "judges": 0.60}
"""Rhyme is the craft the genre is judged on first, so it gets a large share; the judges cover everything else."""


def judge_scale(score: float) -> float:
    """Map a 1-5 judge score to 0-1."""
    return (score - 1) / 4


@dataclass(frozen=True)
class FinalScore:
    """A poem's score parts, each on the 0-1 scale."""

    rhyme: float
    length: float
    judges: float | None
    """None when no judge gave a usable verdict."""
    dimensions: dict[str, float]
    """Panel mean per judge dimension, on the 0-1 scale."""

    @property
    def total(self) -> float | None:
        """Weighted mean on 0-100; None without judges, since a rhyme-only score isn't comparable."""
        if self.judges is None:
            return None
        parts = {"rhyme": self.rhyme, "length": self.length, "judges": self.judges}
        return 100 * sum(WEIGHTS[k] * v for k, v in parts.items()) / sum(WEIGHTS.values())


def final_score(rules: RuleScores, panel: PanelResult) -> FinalScore:
    """Combine a poem's rule scores and panel verdicts; dimensions no judge scored are left out."""
    overall = panel.overall
    return FinalScore(
        rhyme=rules.rhyme.score,
        length=rules.length.score,
        judges=judge_scale(overall) if overall is not None else None,
        dimensions={d.key: judge_scale(m) for d in DIMENSIONS if (m := panel.mean(d.key)) is not None},
    )
