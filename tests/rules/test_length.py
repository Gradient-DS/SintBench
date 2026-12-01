import pytest

from sintbench.rules.length import length_balance, syllable_count


def test_syllable_count_counts_diphthongs_once() -> None:
    assert syllable_count("De Sint heeft het al te goed gezien") == 9
    assert syllable_count("Lieve Volkert") == 4
    assert syllable_count("mijn huis") == 2


def test_length_balance_flags_large_differences() -> None:
    lines = ["Hier is Piet", "die zit al heel lang op de pakjesboot te wachten met een grote zak", "kort", "fort"]
    balance = length_balance(lines, [(0, 1), (2, 3)], max_diff=3)
    assert [(p.i, p.j) for p in balance.unbalanced] == [(0, 1)]
    assert balance.score == 0.5


def test_length_balance_without_pairs() -> None:
    balance = length_balance(["een regel"], [])
    assert balance.score == 0.0 and balance.mean_diff == 0.0 and not balance.unbalanced


def test_mean_diff_and_custom_threshold() -> None:
    lines = ["hier is Piet", "hier is de goede Piet", "kort", "fort"]
    balance = length_balance(lines, [(0, 1), (2, 3)], max_diff=1)
    assert [p.diff for p in balance.pairs] == [3, 0]
    assert balance.mean_diff == 1.5
    assert balance.score == 0.5


def test_syllable_count_of_empty_line() -> None:
    assert syllable_count("") == 0
    assert syllable_count("...!") == 0


def test_pair_index_out_of_range_raises() -> None:
    with pytest.raises(IndexError):
        length_balance(["een regel"], [(0, 1)])
