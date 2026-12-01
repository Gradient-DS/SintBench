"""Build the human reference collection from a manifest and save it as `data/private/human_poems.json`.

The file has the same shape as `own_poems.json` (a "poems" list with "text", "title", "recipient"), so the existing
scripts and notebooks read it, plus provenance and filter results per poem. Rejected candidates go to a separate
"rejected" list for review.

Manual decisions live in each record's `manual` field ({"keep": bool, "note": str}); LLM labels (see `label.py`) in
`label`. Both are carried over by poem id when the collection is rebuilt. A manual decision overrides everything; a
label saying the text is not a surprise poem drops it.
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from sintbench.human.clean import deduplicate, judge, poem_id
from sintbench.human.fetch import FetchError, fetch
from sintbench.human.parse import Candidate, Manifest, Source, extract

log = logging.getLogger(__name__)


@dataclass
class SourceReport:
    """Page and poem counts for one source, for the build summary."""

    pages: int = 0
    failed_pages: int = 0
    candidates: int = 0
    kept: int = 0
    rejected: Counter = field(default_factory=Counter)
    """Rejection reason (without numbers) → count."""


def collect(source: Source, *, offline: bool = False) -> tuple[list[Candidate], SourceReport]:
    """Fetch every page of a source and extract candidates; failed pages are logged and counted, not raised."""
    report = SourceReport()
    candidates: list[Candidate] = []
    for page in source.pages:
        report.pages += 1
        try:
            fetched = fetch(page.url, snapshot=page.snapshot, offline=offline)
        except FetchError as error:
            report.failed_pages += 1
            log.warning("%s: %s", source.id, error)
            continue
        found = extract(source, page, fetched.html, fetched.captured)
        if not found:
            log.warning("%s: selector %r matched nothing on %s", source.id, source.selector, fetched.final_url)
        candidates.extend(found)
    report.candidates = len(candidates)
    return candidates, report


def _reason_key(reason: str) -> str:
    """Group rejection reasons for the summary: "rhyme 0.31 (AABB)" → "rhyme", "4 lines" → "lines"."""
    if reason.startswith("rhyme"):
        return "low rhyme"
    if reason.endswith(" lines"):
        return "line count"
    if reason.startswith("dated"):
        return "after cutoff"
    if reason.startswith("duplicate"):
        return "duplicate"
    return reason


CARRIED = ("manual", "label")
"""Record fields that come from outside the scraper and survive a rebuild."""


def load_carried(path: Path) -> dict[str, dict]:
    """Poem id → the `CARRIED` fields that are set, from a previously saved collection."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    carried = {}
    for record in data.get("poems", []) + data.get("rejected", []):
        fields = {key: record[key] for key in CARRIED if record.get(key)}
        if fields:
            carried[record["id"]] = fields
    return carried


def decide(record: dict) -> tuple[bool, str | None]:
    """Final keep decision and, when dropped, the reason group for the report."""
    if record.get("manual"):
        return record["manual"]["keep"], None if record["manual"]["keep"] else "manual"
    if not record["auto_keep"]:
        return False, _reason_key(record["reason"] or "")
    if record.get("label") and not record["label"]["surprise_poem"]:
        return False, "not a surprise poem (label)"
    return True, None


def split_kept(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Re-apply `decide`, e.g. after new labels arrive, without rebuilding: (kept, rejected)."""
    poems, rejected = [], []
    for record in records:
        (poems if decide(record)[0] else rejected).append(record)
    return poems, rejected


def build(manifest: Manifest, *, offline: bool = False, previous: Path | None = None) -> tuple[dict, dict]:
    """Fetch, extract and filter every source. Returns the collection (JSON-ready) and a report per source id."""
    carried = load_carried(previous) if previous else {}
    kinds = {s.id: s.kind for s in manifest.sources}
    records: dict[str, dict] = {}
    reports: dict[str, SourceReport] = {}

    for source in manifest.sources:
        candidates, reports[source.id] = collect(source, offline=offline)
        for candidate in candidates:
            verdict = judge(candidate, manifest.cutoff, trim=source.trim)
            text = verdict.text
            pid = poem_id(source.id, text)
            if pid in records:  # same poem twice on one source (e.g. listed on two pages)
                continue
            records[pid] = {
                "id": pid,
                "source_id": source.id,
                "kind": kinds[source.id],
                "url": candidate.url,
                "date": candidate.date.isoformat() if candidate.date else None,
                "title": candidate.title,
                "page_title": candidate.page_title,
                "recipient": carried.get(pid, {}).get("label", {}).get("recipient"),
                "text": text,
                "sign_off": verdict.sign_off,
                "lines": verdict.lines,
                "scheme": verdict.scheme,
                "rhyme": round(verdict.rhyme, 3) if verdict.rhyme is not None else None,
                "auto_keep": verdict.keep,
                "reason": verdict.reason,
                "manual": carried.get(pid, {}).get("manual"),
                "label": carried.get(pid, {}).get("label"),
            }

    auto_kept = [r for r in records.values() if r["auto_keep"]]
    duplicates = deduplicate(
        (r["id"], r["text"], date.fromisoformat(r["date"]) if r["date"] else None) for r in auto_kept
    )
    for pid, original in duplicates.items():
        records[pid]["auto_keep"] = False
        records[pid]["reason"] = f"duplicate of {original}"

    poems, rejected = [], []
    for record in sorted(records.values(), key=lambda r: (r["source_id"], r["date"] or "", r["id"])):
        keep, reason = decide(record)
        report = reports[record["source_id"]]
        if keep:
            report.kept += 1
        else:
            report.rejected[reason] += 1
        (poems if keep else rejected).append(record)

    collection = {
        "collection": "Human-written Sinterklaas poems (web, before the cutoff)",
        "author": "various",
        "cutoff": manifest.cutoff.isoformat(),
        "built": datetime.now(UTC).isoformat(timespec="seconds"),
        "poems": poems,
        "rejected": rejected,
    }
    return collection, reports


def save(collection: dict, path: Path) -> None:
    """Write as UTF-8 JSON, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def summary(collection: dict) -> dict[str, Counter]:
    """Counts over kept poems for a quick look: per kind, scheme and line count."""
    out: dict[str, Counter] = defaultdict(Counter)
    for poem in collection["poems"]:
        out["kind"][poem["kind"]] += 1
        out["scheme"][poem["scheme"]] += 1
        out["lines"][poem["lines"]] += 1
    return out
