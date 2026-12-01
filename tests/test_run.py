import csv
import json

import pytest
from support import verdict_json

from sintbench import run
from sintbench.challenges import load_challenges
from sintbench.judges import DIMENSION_KEYS, panel
from sintbench.llm import Completion
from sintbench.models import Lineup, Model

POEM = "Sanne, je bent altijd laat,\nterwijl de rest al bij de stand-up staat."
LINEUP = Lineup(
    contestants=(Model("writer", "acme", "open"), Model("broken", "other", "small"), Model("silent", "quiet")),
    judges=(Model("judge-a", "acme"), Model("judge-b", "jury")),
)


def completion(model, text, finish_reason="stop"):
    return Completion(
        model=model, text=text, seconds=2.0, prompt_tokens=10, completion_tokens=20, finish_reason=finish_reason
    )


@pytest.fixture
def fake_models(monkeypatch):
    """Contestants: `writer` writes a poem, `broken` raises, `silent` answers empty. Judges always score 4."""
    calls = []

    def generate(model, system, user, *, max_tokens=None, cache_dir=None, refresh=False):
        calls.append((model, cache_dir))
        if model == "broken":
            raise RuntimeError("model not available")
        return completion(model, POEM if model == "writer" else "", "stop" if model == "writer" else "length")

    def judge(model, system, user, *, max_tokens=None, cache_dir=None, refresh=False):
        return completion(model, verdict_json(4))

    monkeypatch.setattr(run, "complete", generate)
    monkeypatch.setattr(panel, "complete", judge)
    return calls


def test_generate_poems_keeps_good_poems_and_records_failures(fake_models, tmp_path):
    challenges = list(load_challenges())[:2]
    poems, failures = run.generate_poems(LINEUP, challenges, samples=2, cache_dir=tmp_path)

    assert [p.id for p in poems] == [f"{c.id}/writer/{s}" for c in challenges for s in (1, 2)]
    assert failures[f"{challenges[0].id}/broken/1"] == "model not available"
    assert failures[f"{challenges[0].id}/silent/2"] == "empty answer (finish reason length)"
    assert len(failures) == 2 * 2 * 2
    assert {d for m, d in fake_models if m == "writer"} == {tmp_path / "sample-1", tmp_path / "sample-2"}


def test_full_run_writes_browsable_results(fake_models, tmp_path):
    challenges = list(load_challenges())[:2]
    poems, failures = run.generate_poems(LINEUP, challenges, cache_dir=tmp_path / "gen")
    panels = run.judge_run(poems, LINEUP.judges, cache_dir=tmp_path / "judge")
    out = tmp_path / "runs" / "test"
    run.write_run(out, poems, panels, LINEUP, failures, samples=1)

    written = [json.loads(line) for line in (out / "poems.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [p["id"] for p in written] == [f"{c.id}/writer/1" for c in challenges]
    assert written[0]["text"] == POEM and written[0]["completion_tokens"] == 20

    verdicts = [json.loads(line) for line in (out / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {v["judge"] for v in verdicts} == {"judge-b"}  # judge-a is from the writer's own family
    assert set(verdicts[0]["scores"]) == set(DIMENSION_KEYS)
    assert verdicts[0]["scores"]["humor"] == {"score": 4, "reason": "humor reason"}

    with (out / "scores.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["challenge"] for r in rows] == [c.id for c in challenges]
    assert float(rows[0]["judges"]) == pytest.approx(0.75) and rows[0]["judges_scored"] == "1"
    assert rows[0]["lines_asked"] == str(challenges[0].lines)

    meta = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert meta["poems"] == 2 and meta["samples_per_challenge"] == 1
    assert len(meta["generation_failures"]) == 4 and meta["judge_failures"] == {}
    assert [j["max_tokens"] for j in meta["judges"]] == [4000, 4000]


def test_write_run_records_judge_failures_and_handles_no_poems(monkeypatch, tmp_path):
    challenge = next(iter(load_challenges()))
    poem = run.Poem(challenge, Model("writer", "acme"), 1, completion("writer", POEM))
    failed = panel.PanelResult(verdicts=(), failures={"judge-b": "no usable verdict"})
    run.write_run(tmp_path / "a", [poem], [failed], LINEUP, {}, samples=1)
    meta = json.loads((tmp_path / "a" / "run.json").read_text(encoding="utf-8"))
    assert meta["judge_failures"] == {f"{challenge.id}/writer/1 <- judge-b": "no usable verdict"}
    with (tmp_path / "a" / "scores.csv").open(encoding="utf-8") as f:
        [row] = list(csv.DictReader(f))
    assert row["total"] == "" and row["judges_failed"] == "1"

    run.write_run(tmp_path / "b", [], [], LINEUP, {}, samples=1)
    assert (tmp_path / "b" / "scores.csv").read_text(encoding="utf-8") == ""
