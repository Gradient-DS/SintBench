"""Charts for inspecting poems in notebooks. Needs matplotlib (in the `notebook` dependency group).

Colors: poems are categorical series (blue, orange, ... in fixed order); rhyme kinds are states and use the status
colors, always with a text label next to them so color is never the only cue.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from sintbench.judges import DIMENSIONS, PanelResult
from sintbench.rules import RuleScores, line_details
from sintbench.rules.rhyme import RhymeKind
from sintbench.scoring import WEIGHTS, FinalScore

SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e4e3df"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100")
"""Categorical slots in fixed order; a chart with more poems than slots should be split."""

KIND_COLORS = {
    RhymeKind.PERFECT: "#0ca30c",
    RhymeKind.NEAR: "#fab219",
    RhymeKind.IDENTICAL: "#d03b3b",
    RhymeKind.NONE: "#d03b3b",
}
FREE_COLOR = "#c3c2b7"
MEAN_COLUMN_X = 5.9
"""x position of the column with panel means in the judge chart, right of the 1-5 scale."""
KIND_LABELS = {
    RhymeKind.PERFECT: "perfect rhyme",
    RhymeKind.NEAR: "near rhyme",
    RhymeKind.IDENTICAL: "same word",
    RhymeKind.NONE: "no rhyme",
}


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT_SECONDARY, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _check_series(names) -> None:
    if len(names) > len(SERIES):
        raise ValueError(f"at most {len(SERIES)} poems per chart, got {len(names)}")


def plot_judge_scores(results: Mapping[str, PanelResult]) -> Figure:
    """Dot plot per dimension: small dots are single judges, the large dot with its value is the panel mean."""
    names = list(results)
    _check_series(names)
    rows = [d.name for d in DIMENSIONS]
    offsets = [(i - (len(names) - 1) / 2) * 0.28 for i in range(len(names))]

    fig, ax = plt.subplots(figsize=(8, 0.6 * len(rows) + 1.2), facecolor=SURFACE)
    _style(ax)
    for name, color, offset in zip(names, SERIES, offsets, strict=False):
        result = results[name]
        for row, dimension in enumerate(DIMENSIONS):
            y = row + offset
            scores = [v.scores[dimension.key].score for v in result.verdicts]
            ax.scatter(scores, [y] * len(scores), s=28, color=color, alpha=0.35, linewidths=0, zorder=2)
            mean = result.mean(dimension.key)
            if mean is not None:
                ax.scatter([mean], [y], s=90, color=color, edgecolors=SURFACE, linewidths=2, zorder=3)
                # Means in a column right of the scale, so they never sit on top of a judge's dot.
                ax.text(MEAN_COLUMN_X, y, f"{mean:.1f}", va="center", ha="right", fontsize=8, color=TEXT_SECONDARY)
    ax.text(MEAN_COLUMN_X, -0.6, "mean", va="center", ha="right", fontsize=8, color=TEXT_SECONDARY)
    ax.set_yticks(range(len(rows)), rows, color=TEXT)
    ax.set_ylim(len(rows) - 0.5, -0.8)
    ax.set_xlim(0.6, MEAN_COLUMN_X + 0.1)
    ax.set_xticks(range(1, 6))
    ax.set_xlabel("score (1-5); small dots are single judges, large dots the panel mean", color=TEXT_SECONDARY)
    ax.legend(
        handles=[Patch(color=c, label=n) for n, c in zip(names, SERIES, strict=False)],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.18),
        ncol=len(names),
        frameon=False,
    )
    ax.set_title("Judge scores per dimension", loc="left", color=TEXT, fontsize=12)
    fig.tight_layout()
    return fig


def plot_overview(scores: Mapping[str, FinalScore]) -> Figure:
    """Everything on one 0-100 scale: the final score, its three parts, and the judge dimensions.

    The judge dimensions are mapped from 1-5 to 0-100. Grouped bars per row, one color per poem; empty bars mean there
    is no score.
    """
    names = list(scores)
    _check_series(names)
    rows: list[tuple[str, Callable[[FinalScore], float | None]]] = [
        ("Eindscore", lambda f: f.total / 100 if f.total is not None else None),
        ("", lambda f: None),
        (f"Rijm ({WEIGHTS['rhyme']:.0%})", lambda f: f.rhyme),
        (f"Lengtebalans ({WEIGHTS['length']:.0%})", lambda f: f.length),
        (f"Jury ({WEIGHTS['judges']:.0%})", lambda f: f.judges),
        ("", lambda f: None),
    ]
    rows += [(f"  {d.name}", lambda f, key=d.key: f.dimensions.get(key)) for d in DIMENSIONS]
    height = 0.8 / len(names)

    fig, ax = plt.subplots(figsize=(8, 0.42 * len(rows) * max(1, len(names) / 2) + 1.4), facecolor=SURFACE)
    _style(ax)
    for i, (name, color) in enumerate(zip(names, SERIES, strict=False)):
        for row, (_, value_of) in enumerate(rows):
            value = value_of(scores[name])
            if value is None:
                continue
            y = row + (i - (len(names) - 1) / 2) * height
            ax.barh(y, value, height=height - 0.04, color=color)
            ax.annotate(
                f"{100 * value:.0f}",
                (value, y),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                fontsize=8,
                color=TEXT_SECONDARY,
            )
    labels = [label for label, _ in rows]
    ax.set_yticks(range(len(rows)), labels, color=TEXT)
    for tick, label in zip(ax.get_yticklabels(), labels, strict=True):
        if label == "Eindscore":
            tick.set_fontweight("bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0", "25", "50", "75", "100"])
    ax.set_xlabel("score (0-100); judge dimensions mapped from 1-5", color=TEXT_SECONDARY)
    ax.legend(
        handles=[Patch(color=c, label=n) for n, c in zip(names, SERIES, strict=False)],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.1),
        ncol=len(names),
        frameon=False,
    )
    ax.set_title("Overview: final score and its parts", loc="left", color=TEXT, fontsize=12)
    fig.tight_layout()
    return fig


def plot_rhyme_map(scores: Mapping[str, RuleScores]) -> Figure:
    """One panel per poem: a bar per line with its syllable count, colored by how well it rhymes with its partner.

    Rhyme partners should end in the same color and have bars of about the same length.
    """
    names = list(scores)
    details = {name: line_details(scores[name]) for name in names}
    max_lines = max(len(d) for d in details.values())
    max_syllables = max((line.syllables for d in details.values() for line in d), default=1)

    fig, axes = plt.subplots(
        1, len(names), figsize=(6.5 * len(names), 0.32 * max_lines + 1.6), facecolor=SURFACE, squeeze=False
    )
    for ax, name in zip(axes[0], names, strict=True):
        _style(ax)
        lines = details[name]
        for line in lines:
            y = line.number
            color = KIND_COLORS[line.kind] if line.kind else FREE_COLOR
            ax.barh(y, line.syllables, height=0.72, color=color)
            label = f"{KIND_LABELS[line.kind]} with {line.partner}" if line.kind else "free line"
            if line.violation:
                label += ", rhymes where it shouldn't"
            ax.annotate(
                label,
                (line.syllables, y),
                xytext=(5, 0),
                textcoords="offset points",
                va="center",
                fontsize=7.5,
                color=TEXT_SECONDARY,
            )
        last_words = [" ".join(line.text.split()[-2:]) for line in lines]
        ax.set_yticks(
            [line.number for line in lines],
            [f"{line.number:>2} {line.letter}  …{words}" for line, words in zip(lines, last_words, strict=True)],
            fontsize=8,
            color=TEXT,
        )
        ax.set_ylim(max_lines + 0.6, 0.4)
        ax.set_xlim(0, max_syllables * 1.9)
        ax.set_xlabel("syllables", color=TEXT_SECONDARY)
        ax.set_title(name, loc="left", color=TEXT, fontsize=11)
    fig.legend(
        handles=[
            Patch(color=KIND_COLORS[RhymeKind.PERFECT], label="perfect rhyme"),
            Patch(color=KIND_COLORS[RhymeKind.NEAR], label="near rhyme"),
            Patch(color=KIND_COLORS[RhymeKind.NONE], label="no rhyme or same word"),
        ]
        + [Patch(color=FREE_COLOR, label="free line")],
        loc="lower center",
        ncol=4,
        frameon=False,
    )
    fig.suptitle("Rhyme and line length per line", x=0.01, ha="left", color=TEXT, fontsize=12)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    return fig
