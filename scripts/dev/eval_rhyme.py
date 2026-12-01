"""Evaluate the rhyme checker against hand-labelled line pairs.

Usage: uv run python scripts/dev/eval_rhyme.py [path/to/pairs.csv]
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sintbench.paths import LABELS_DIR
from sintbench.rules.rhyme import RhymeKind, RhymeResult, rhymes

DEFAULT_PATH = LABELS_DIR / "rhyme_pairs.csv"
KINDS = [k.value for k in RhymeKind]


def _fmt_result(row: dict[str, str], result: RhymeResult) -> str:
    flag = " (stress mismatch)" if result.stress_mismatch else ""
    return (
        f"  [{row['category']}] {row['a']!r} / {row['b']!r}: labelled {row['label']}, got {result.kind}{flag}\n"
        f"      {result.a.ipa}  |  {result.b.ipa}" + (f"\n      note: {row['note']}" if row["note"] else "")
    )


def main(path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    confusion: Counter[tuple[str, str]] = Counter()
    tp = fp = fn = tn = 0
    per_category: dict[str, list[bool]] = defaultdict(list)
    binary_errors, kind_errors = [], []

    for row in rows:
        result = rhymes(row["a"], row["b"])
        label = RhymeKind(row["label"])
        confusion[(label.value, result.kind.value)] += 1
        correct = label.rhymes == result.rhymes
        per_category[row["category"]].append(correct)
        if label.rhymes and result.rhymes:
            tp += 1
        elif result.rhymes:
            fp += 1
        elif label.rhymes:
            fn += 1
        else:
            tn += 1
        if not correct:
            binary_errors.append(_fmt_result(row, result))
        elif label != result.kind:
            kind_errors.append(_fmt_result(row, result))

    n = len(rows)
    print(f"{n} pairs from {path}\n")
    print("Confusion (rows: label, columns: predicted)")
    print(" " * 11 + "".join(f"{k:>11}" for k in KINDS))
    for label in KINDS:
        print(f"{label:>11}" + "".join(f"{confusion[(label, pred)]:>11}" for pred in KINDS))

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    exact = sum(confusion[(k, k)] for k in KINDS) / n
    print(f"\nRhymes yes/no: accuracy {(tp + tn) / n:.1%}, precision {precision:.1%}, recall {recall:.1%}")
    print(f"Exact kind:    accuracy {exact:.1%}\n")

    print("Per category (yes/no accuracy)")
    for category, results in per_category.items():
        print(f"  {category:<16} {sum(results)}/{len(results)}")

    print(f"\nYes/no errors ({len(binary_errors)})")
    print("\n".join(binary_errors) or "  none")
    print(f"\nRight yes/no, wrong kind ({len(kind_errors)})")
    print("\n".join(kind_errors) or "  none")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH)
