from sintbench.models import load_lineup


def test_lineup_loads():
    lineup = load_lineup()
    assert lineup.contestants and len(lineup.judges) == 5
