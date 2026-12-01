"""Rule-based scores ("Vorm"): rhyme, rhyme scheme and line-length balance, all offline. See docs/scoring.md."""

from sintbench.rules.length import MAX_SYLLABLE_DIFF, LengthBalance, length_balance, syllable_count
from sintbench.rules.poem import LineDetail, RuleScores, clean_poem, line_details, score_rules
from sintbench.rules.rhyme import RhymeKind, RhymeResult, line_ending, rhymes
from sintbench.rules.scheme import FREE, SchemeScore, detect_scheme, poem_lines, score_scheme, scoring_scheme

__all__ = [
    "FREE",
    "MAX_SYLLABLE_DIFF",
    "LengthBalance",
    "LineDetail",
    "RhymeKind",
    "RhymeResult",
    "RuleScores",
    "SchemeScore",
    "clean_poem",
    "detect_scheme",
    "length_balance",
    "line_details",
    "line_ending",
    "poem_lines",
    "rhymes",
    "score_rules",
    "score_scheme",
    "scoring_scheme",
    "syllable_count",
]
