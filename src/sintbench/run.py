"""A full benchmark run: every contestant writes poems for every challenge and the judge panel scores them.

The results are written as plain files that can be committed and browsed.

Every model answer is cached (`results/cache/`), so a run that fails halfway is resumed by running it again: finished
calls come from the cache and only the missing ones are made. Poems that couldn't be generated are listed in
`run.json` and left out of judging.

Output, in `results/runs/<run id>/`:

- `poems.jsonl`: one generated poem per line, with the challenge, model and token usage;
- `verdicts.jsonl`: one judge verdict per line, with a score and a reason per dimension;
- `scores.csv`: one row per poem with the rule scores, the panel means and the final score;
- `run.json`: settings, lineup and failures, so the numbers can be traced to how they were made.
"""

from __future__ import annotations

import csv
import json
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from sintbench.challenges import GENERATION_MAX_TOKENS, Challenge, render_prompt
from sintbench.judges import DIMENSION_KEYS, PROMPT_VERSION, PanelResult, PoemToJudge, judge_max_tokens, judge_poems
from sintbench.llm import Completion, complete, map_concurrently
from sintbench.models import Lineup, Model
from sintbench.paths import CACHE_DIR
from sintbench.rules import score_rules
from sintbench.scoring import WEIGHTS, final_score

log = logging.getLogger(__name__)

GENERATION_CACHE = CACHE_DIR / "generation"
JUDGE_CACHE = CACHE_DIR / "judge"


@dataclass(frozen=True)
class Poem:
    """One generated poem and the completion it came from."""

    challenge: Challenge
    model: Model
    sample: int
    """1-based; each sample has its own cache folder, so samples of the same prompt are separate calls."""
    completion: Completion

    @property
    def id(self) -> str:
        """`<challenge>/<model>/<sample>`, unique within a run."""
        return f"{self.challenge.id}/{self.model.name}/{self.sample}"


def generate_poems(
    lineup: Lineup, challenges: Sequence[Challenge], samples: int = 1, cache_dir: Path = GENERATION_CACHE
) -> tuple[list[Poem], dict[str, str]]:
    """Every contestant writes `samples` poems per challenge, concurrently.

    Returns the poems and, keyed by poem id, the ones that failed or came back empty.
    """
    tasks = [(c, m, s) for c in challenges for m in lineup.contestants for s in range(1, samples + 1)]

    def write(task: tuple[Challenge, Model, int]) -> Completion:
        challenge, model, sample = task
        system, user = render_prompt(challenge)
        return complete(
            model.name, system, user, max_tokens=GENERATION_MAX_TOKENS, cache_dir=cache_dir / f"sample-{sample}"
        )

    poems, failures = [], {}
    for (challenge, model, sample), outcome in zip(tasks, map_concurrently(write, tasks), strict=True):
        poem_id = f"{challenge.id}/{model.name}/{sample}"
        if isinstance(outcome, Exception):
            failures[poem_id] = str(outcome)
        elif not outcome.text:
            failures[poem_id] = f"empty answer (finish reason {outcome.finish_reason})"
        else:
            poems.append(Poem(challenge, model, sample, outcome))
    log.info("generated %d poems, %d failed", len(poems), len(failures))
    return poems, failures


def judge_run(poems: Sequence[Poem], judges: Sequence[Model], cache_dir: Path = JUDGE_CACHE) -> list[PanelResult]:
    """Judge every poem with the panel; judges from the poem's own model family sit it out."""
    to_judge = [
        PoemToJudge(
            text=p.completion.text,
            roast_level=p.challenge.roast_level,
            assignment=render_prompt(p.challenge)[1],
            author_provider=p.model.provider,
        )
        for p in poems
    ]
    return judge_poems(to_judge, judges=judges, cache_dir=cache_dir)


def score_row(poem: Poem, panel: PanelResult) -> dict:
    """One `scores.csv` row: final score and its parts, panel means per dimension, and line and judge counts."""
    rules = score_rules(poem.completion.text, poem.challenge.scoring_scheme)
    final = final_score(rules, panel)
    return {
        "challenge": poem.challenge.id,
        "category": poem.challenge.category,
        "model": poem.model.name,
        "group": poem.model.group,
        "sample": poem.sample,
        "total": _round(final.total),
        "rhyme": _round(final.rhyme),
        "length": _round(final.length),
        "judges": _round(final.judges),
        **{key: _round(panel.mean(key)) for key in DIMENSION_KEYS},
        "lines": len(rules.lines),
        "lines_asked": poem.challenge.lines,
        "judges_scored": len(panel.verdicts),
        "judges_failed": len(panel.failures),
    }


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def write_run(
    out_dir: Path,
    poems: Sequence[Poem],
    panels: Sequence[PanelResult],
    lineup: Lineup,
    generation_failures: dict[str, str],
    samples: int,
) -> None:
    """Write the run's output files to `out_dir`, overwriting any from an earlier run there."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "poems.jsonl").open("w", encoding="utf-8") as f:
        for p in poems:
            record = {
                "id": p.id,
                "challenge": p.challenge.id,
                "model": p.model.name,
                "sample": p.sample,
                "text": p.completion.text,
                "finish_reason": p.completion.finish_reason,
                "prompt_tokens": p.completion.prompt_tokens,
                "completion_tokens": p.completion.completion_tokens,
                "seconds": round(p.completion.seconds, 1),
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    judge_failures = {}
    with (out_dir / "verdicts.jsonl").open("w", encoding="utf-8") as f:
        for p, panel in zip(poems, panels, strict=True):
            for v in panel.verdicts:
                record = {
                    "poem": p.id,
                    "judge": v.judge.name,
                    "scores": {k: {"score": s.score, "reason": s.reason} for k, s in v.scores.items()},
                    "prompt_tokens": v.prompt_tokens,
                    "completion_tokens": v.completion_tokens,
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            for judge, error in panel.failures.items():
                judge_failures[f"{p.id} <- {judge}"] = error

    rows = [score_row(p, panel) for p, panel in zip(poems, panels, strict=True)]
    with (out_dir / "scores.csv").open("w", encoding="utf-8", newline="") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    meta = {
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
        "judge_prompt": PROMPT_VERSION,
        "samples_per_challenge": samples,
        "generation_max_tokens": GENERATION_MAX_TOKENS,
        "weights": WEIGHTS,
        "contestants": [asdict(m) for m in lineup.contestants],
        "judges": [asdict(m) | {"max_tokens": judge_max_tokens(m)} for m in lineup.judges],
        "poems": len(poems),
        "generation_failures": generation_failures,
        "judge_failures": judge_failures,
    }
    (out_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("wrote %d poems and %d verdicts to %s", len(poems), sum(len(p.verdicts) for p in panels), out_dir)
