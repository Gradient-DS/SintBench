"""Rule-based scores ("Vorm"), all offline.

- `rhyme`: do two lines rhyme (phonemes via the bundled espeak-ng)
- `scheme`: does a poem follow an instructed rhyme scheme
- `length`: are rhyme partners about equally long
- `poem`: all of the above for one poem, plus a per-line view
"""

from sintbench.rules.length import MAX_SYLLABLE_DIFF, LengthBalance, length_balance, syllable_count
from sintbench.rules.poem import LineDetail, RuleScores, line_details, score_rules
from sintbench.rules.rhyme import RhymeKind, RhymeResult, line_ending, rhymes
from sintbench.rules.scheme import FREE, SchemeScore, poem_lines, score_scheme, scoring_scheme

__all__ = [
    "FREE",
    "MAX_SYLLABLE_DIFF",
    "LengthBalance",
    "LineDetail",
    "RhymeKind",
    "RhymeResult",
    "RuleScores",
    "SchemeScore",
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
