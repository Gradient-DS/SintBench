import pytest

from sintbench.models import Model, Price, load_lineup


def test_default_lineup_loads():
    lineup = load_lineup()
    assert lineup.contestants and len(lineup.judges) == 5
    assert all(isinstance(m, Model) and m.provider for m in lineup.contestants + lineup.judges)


def test_price_cost_is_per_million_tokens():
    assert Price(input=3.0, output=15.0).cost(1_000_000, 2_000_000) == pytest.approx(33.0)
    assert Price(input=3.0, output=15.0).cost(0, 0) == 0


def test_lineup_with_price_override(tmp_path):
    path = tmp_path / "models.yaml"
    path.write_text(
        "contestants:\n"
        "  - {name: a, provider: x, group: open, price: {input: 1.0, output: 2.0}}\n"
        "judges:\n"
        "  - {name: b, provider: y, max_tokens: 12000}\n",
        encoding="utf-8",
    )
    lineup = load_lineup(path)
    assert lineup.contestants == (Model("a", "x", "open", Price(1.0, 2.0)),)
    assert lineup.judges == (Model("b", "y", max_tokens=12_000),)


@pytest.mark.parametrize(
    "text, error",
    [
        ("judges: []\n", KeyError),
        ("contestants:\n  - {name: a}\njudges: []\n", TypeError),
        ("contestants:\n  - {name: a, provider: x, colour: red}\njudges: []\n", TypeError),
    ],
)
def test_invalid_lineup_raises(tmp_path, text, error):
    path = tmp_path / "models.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(error):
        load_lineup(path)
