import matplotlib

matplotlib.use("Agg")  # no display in tests; must be set before pyplot is imported

import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from sintbench.judges import DIMENSIONS, PanelResult, Score, Verdict  # noqa: E402
from sintbench.models import Model  # noqa: E402
from sintbench.plots import SERIES, plot_judge_scores, plot_overview, plot_rhyme_map  # noqa: E402
from sintbench.rules import score_rules  # noqa: E402
from sintbench.scoring import final_score  # noqa: E402

POEM = """Sinterklaas zat in zijn boek te lezen,
wie er dit jaar braaf was geweest.
Hij keek naar Piet en zag het meteen,
die at het snoepgoed op in zijn eentje alleen."""


@pytest.fixture(autouse=True)
def close_figures():
    yield
    plt.close("all")


def panel(*scores: int) -> PanelResult:
    verdicts = tuple(
        Verdict(Model(f"j{i}", f"p{i}"), {d.key: Score(s, "") for d in DIMENSIONS}, 1.0, 1, 1, False)
        for i, s in enumerate(scores)
    )
    return PanelResult(verdicts=verdicts, failures={})


def texts(fig) -> list[str]:
    return [t.get_text() for ax in fig.axes for t in ax.texts] + [
        t.get_text() for ax in fig.axes for t in ax.get_yticklabels()
    ]


def test_judge_scores_shows_means_per_poem():
    fig = plot_judge_scores({"own": panel(2, 4), "model": panel(5)})
    ax = fig.axes[0]
    labels = texts(fig)
    assert "3.0" in labels and "5.0" in labels and "mean" in labels
    assert [t.get_text() for t in ax.get_yticklabels()] == [d.name for d in DIMENSIONS]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["own", "model"]


def test_judge_scores_skips_panel_without_verdicts():
    fig = plot_judge_scores({"empty": PanelResult((), {"j": "down"})})
    assert "mean" in texts(fig) and not any(t.replace(".", "").isdigit() for t in texts(fig))


def test_overview_shows_final_score_and_parts():
    rules = score_rules(POEM, "AABB")
    fig = plot_overview({"own": final_score(rules, panel(5)), "none": final_score(rules, PanelResult((), {}))})
    labels = [t.get_text() for t in fig.axes[0].get_yticklabels()]
    assert labels[0] == "Eindscore" and "Rijm (30%)" in labels and "  Humor" in labels
    assert "100" in texts(fig)  # the judges' 5s map to 100


def test_rhyme_map_labels_every_line(caplog):
    rules = {"aabb": score_rules(POEM, "AABB"), "free": score_rules(POEM, "AxBB"), "abab": score_rules(POEM, "ABAB")}
    fig = plot_rhyme_map(rules)
    assert len(fig.axes) == 3
    labels = texts(fig)
    assert "free line" in labels
    assert any(label.startswith("perfect rhyme with") for label in labels)
    assert any("rhymes where it shouldn't" in label for label in labels)


@pytest.mark.parametrize("plot", [plot_judge_scores, plot_overview])
def test_too_many_poems_for_the_palette(plot):
    with pytest.raises(ValueError, match=f"at most {len(SERIES)} poems"):
        plot({str(i): None for i in range(len(SERIES) + 1)})
