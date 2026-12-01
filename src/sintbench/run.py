"""A full benchmark run: generate, judge and score poems. See docs/running.md for the output files."""

from __future__ import annotations

import csv
import json
import logging
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from sintbench.challenges import GENERATION_MAX_TOKENS, Challenge, ChallengeSet, render_prompt
from sintbench.judges import (
    DIMENSION_KEYS,
    PROMPT_VERSION,
    PanelResult,
    PoemToJudge,
    Score,
    Verdict,
    judge_max_tokens,
    judge_poems,
)
from sintbench.llm import Completion, complete, map_concurrently
from sintbench.models import Lineup, Model, parse_model
from sintbench.paths import CACHE_DIR
from sintbench.rules import clean_poem, score_rules
from sintbench.scoring import WEIGHTS, JudgeOffsets, centred_mean, final_score, judge_offsets

log = logging.getLogger(__name__)

GENERATION_CACHE = CACHE_DIR / "generation"
JUDGE_CACHE = CACHE_DIR / "judge"

OK = "ok"
NO_POEM = "no poem"
NO_VERDICT = "no verdict"
"""Values of `status` in `scores.csv`. A poem that wasn't written or wasn't judged scores 0, so failing on a challenge
never raises a model's mean; run again to retry those calls."""
JUDGE_FAILURE_SEPARATOR = " <- "
SCORE_FIELDS = (
    *("challenge", "category", "model", "group", "sample", "status"),
    *("total", "rhyme", "length", "judges", "judges_raw"),
    *DIMENSION_KEYS,
    *("lines", "lines_asked", "lines_dropped", "judges_scored", "judges_failed"),
)
"""Columns of `scores.csv`."""


@dataclass(frozen=True)
class Poem:
    """One generated poem and the completion it came from."""

    challenge: Challenge
    model: Model
    sample: int
    """1-based; samples get separate cache folders, so they aren't cache hits of each other."""
    completion: Completion

    @property
    def text(self) -> str:
        """The poem as judged and scored: the answer without leaked reasoning or code fences."""
        return clean_poem(self.completion.text)

    @property
    def id(self) -> str:
        """`<challenge>/<model>/<sample>`, unique within a run."""
        return f"{self.challenge.id}/{self.model.name}/{self.sample}"


def generation_max_tokens(model: Model) -> int:
    """The contestant's own cap from `benchmark/models.yaml`, else `GENERATION_MAX_TOKENS`."""
    return model.max_tokens or GENERATION_MAX_TOKENS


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
            model.name, system, user, max_tokens=generation_max_tokens(model), cache_dir=cache_dir / f"sample-{sample}"
        )

    poems, failures = [], {}
    for (challenge, model, sample), outcome in zip(tasks, map_concurrently(write, tasks), strict=True):
        poem_id = f"{challenge.id}/{model.name}/{sample}"
        if isinstance(outcome, Exception):
            failures[poem_id] = str(outcome)
        elif not outcome.text:
            failures[poem_id] = f"empty answer (finish reason {outcome.finish_reason})"
        elif not clean_poem(outcome.text):
            failures[poem_id] = "the answer holds reasoning that can't be separated from the poem"
        else:
            poems.append(Poem(challenge, model, sample, outcome))
    log.info("generated %d poems, %d failed", len(poems), len(failures))
    return poems, failures


def judge_run(poems: Sequence[Poem], judges: Sequence[Model], cache_dir: Path = JUDGE_CACHE) -> list[PanelResult]:
    """Judge every poem with the panel; judges from the poem's own model family sit it out."""
    to_judge = [
        PoemToJudge(
            text=p.text,
            roast_level=p.challenge.roast_level,
            assignment=render_prompt(p.challenge)[1],
            author_provider=p.model.provider,
        )
        for p in poems
    ]
    return judge_poems(to_judge, judges=judges, cache_dir=cache_dir)


def score_row(poem: Poem, panel: PanelResult, offsets: JudgeOffsets | None = None) -> dict:
    """One `scores.csv` row: final score and its parts, panel means per dimension, and line and judge counts.

    Panel means are judge-centred with `offsets` (see `scoring.judge_offsets`); `judges_raw` is the uncentred one.
    """
    rules = score_rules(poem.text, poem.challenge.scoring_scheme, lines_asked=poem.challenge.lines)
    final = final_score(rules, panel, offsets)
    return {
        "challenge": poem.challenge.id,
        "category": poem.challenge.category,
        "model": poem.model.name,
        "group": poem.model.group,
        "sample": poem.sample,
        "status": OK if panel.verdicts else NO_VERDICT,
        "total": _round(final.total) if panel.verdicts else 0.0,
        "rhyme": _round(final.rhyme),
        "length": _round(final.length),
        "judges": _round(final.judges),
        "judges_raw": _round(final.judges_raw),
        **{key: _round(centred_mean(panel, key, offsets)) for key in DIMENSION_KEYS},
        "lines": rules.lines_written,
        "lines_asked": poem.challenge.lines,
        "lines_dropped": rules.dropped,
        "judges_scored": len(panel.verdicts),
        "judges_failed": len(panel.failures),
    }


def _split_id(poem_id: str) -> tuple[str, str, int]:
    challenge, rest = poem_id.split("/", 1)
    model, sample = rest.rsplit("/", 1)
    return challenge, model, int(sample)


def _missing_row(poem_id: str, lineup: Lineup, categories: Mapping[str, str]) -> dict:
    challenge, model, sample = _split_id(poem_id)
    groups = {m.name: m.group for m in lineup.contestants}
    return {
        "challenge": challenge,
        "category": categories.get(challenge, ""),
        "model": model,
        "group": groups.get(model, ""),
        "sample": sample,
        "status": NO_POEM,
        "total": 0.0,
    }


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def write_scores(
    out_dir: Path,
    poems: Sequence[Poem],
    panels: Sequence[PanelResult],
    lineup: Lineup,
    generation_failures: Mapping[str, str],
    challenges: Iterable[Challenge] = (),
) -> tuple[list[dict], dict[str, dict[str, float]]]:
    """Write `scores.csv`, one row per poem asked for, and return its rows and the judge offsets used.

    Args:
        challenges: gives the rows of poems that failed to generate their category.
    """
    offsets = judge_offsets(panels)
    rows = [score_row(p, panel, offsets) for p, panel in zip(poems, panels, strict=True)]
    categories = {c.id: c.category for c in challenges} | {p.challenge.id: p.challenge.category for p in poems}
    rows += [_missing_row(poem_id, lineup, categories) for poem_id in generation_failures]
    rows.sort(key=lambda r: (r["challenge"], r["model"], r["sample"]))
    with (out_dir / "scores.csv").open("w", encoding="utf-8", newline="") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=SCORE_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    return rows, offsets


def leaderboard(rows: Iterable[Mapping]) -> str:
    """Mean final score per model over `scores.csv` rows, best first, with the poems that scored 0 for failing."""
    totals, failed = defaultdict(list), defaultdict(int)
    for row in rows:
        totals[row["model"]].append(float(row["total"]))
        failed[row["model"]] += row["status"] != OK
    lines = [f"{'model':<48}{'poems':>6}{'failed':>8}{'mean total':>12}"]
    for model, values in sorted(totals.items(), key=lambda kv: -mean(kv[1])):
        lines.append(f"{model:<48}{len(values):>6}{failed[model]:>8}{mean(values):>12.1f}")
    return "\n".join(lines)


def write_run(
    out_dir: Path,
    poems: Sequence[Poem],
    panels: Sequence[PanelResult],
    lineup: Lineup,
    generation_failures: dict[str, str],
    samples: int,
    challenges: Iterable[Challenge] = (),
) -> list[dict]:
    """Write the run's output files to `out_dir`, overwriting any from an earlier run there.

    Returns the `scores.csv` rows.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "poems.jsonl").open("w", encoding="utf-8") as f:
        for p in poems:
            record = {
                "id": p.id,
                "challenge": p.challenge.id,
                "model": p.model.name,
                "sample": p.sample,
                "text": p.text,
                "finish_reason": p.completion.finish_reason,
                "prompt_tokens": p.completion.prompt_tokens,
                "completion_tokens": p.completion.completion_tokens,
                "seconds": round(p.completion.seconds, 1),
            }
            if p.completion.text != p.text:
                record["raw_text"] = p.completion.text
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
                judge_failures[f"{p.id}{JUDGE_FAILURE_SEPARATOR}{judge}"] = error

    rows, offsets = write_scores(out_dir, poems, panels, lineup, generation_failures, challenges)

    meta = {
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
        "judge_prompt": PROMPT_VERSION,
        "samples_per_challenge": samples,
        "generation_max_tokens": GENERATION_MAX_TOKENS,
        "weights": WEIGHTS,
        "contestants": [asdict(m) | {"max_tokens": generation_max_tokens(m)} for m in lineup.contestants],
        "judges": [asdict(m) | {"max_tokens": judge_max_tokens(m)} for m in lineup.judges],
        "judge_offsets": _rounded_offsets(offsets),
        "poems": len(poems),
        "generation_failures": generation_failures,
        "judge_failures": judge_failures,
    }
    (out_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("wrote %d poems and %d verdicts to %s", len(poems), sum(len(p.verdicts) for p in panels), out_dir)
    return rows


def _rounded_offsets(offsets: JudgeOffsets) -> dict[str, dict[str, float]]:
    return {judge: {key: round(value, 3) for key, value in by_key.items()} for judge, by_key in offsets.items()}


def rescore_run(out_dir: Path, challenges: ChallengeSet) -> list[dict]:
    """Rebuild `scores.csv` from the run's `poems.jsonl`, `verdicts.jsonl` and `run.json`, without calling a model.

    For scoring changes after a run. Returns the new `scores.csv` rows.
    """
    meta_path = out_dir / "run.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    lineup = Lineup(
        contestants=tuple(parse_model(m) for m in meta["contestants"]),
        judges=tuple(parse_model(m) for m in meta["judges"]),
    )
    contestants = {m.name: m for m in lineup.contestants}
    judges = {m.name: m for m in lineup.judges}

    verdicts, failures = defaultdict(list), defaultdict(dict)
    for line in (out_dir / "verdicts.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        scores = {key: Score(entry["score"], entry["reason"]) for key, entry in record["scores"].items()}
        verdicts[record["poem"]].append(
            Verdict(
                judge=judges[record["judge"]],
                scores=scores,
                seconds=0.0,
                prompt_tokens=record["prompt_tokens"],
                completion_tokens=record["completion_tokens"],
                cached=True,
            )
        )
    for key, error in meta["judge_failures"].items():
        poem_id, judge = key.rsplit(JUDGE_FAILURE_SEPARATOR, 1)
        failures[poem_id][judge] = error

    poems, panels = [], []
    for line in (out_dir / "poems.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        completion = Completion(
            model=record["model"],
            text=record.get("raw_text", record["text"]),
            seconds=record["seconds"],
            prompt_tokens=record["prompt_tokens"],
            completion_tokens=record["completion_tokens"],
            finish_reason=record["finish_reason"],
            cached=True,
        )
        poem = Poem(challenges[record["challenge"]], contestants[record["model"]], record["sample"], completion)
        poems.append(poem)
        panels.append(PanelResult(tuple(verdicts[poem.id]), failures[poem.id]))

    rows, offsets = write_scores(out_dir, poems, panels, lineup, meta["generation_failures"], challenges)
    meta |= {
        "rescored": datetime.now(UTC).isoformat(timespec="seconds"),
        "weights": WEIGHTS,
        "judge_offsets": _rounded_offsets(offsets),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("rescored %d poems in %s", len(poems), out_dir)
    return rows
