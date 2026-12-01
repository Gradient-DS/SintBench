"""LLM judges ("Kwaliteit"): the rubric in `rubric`, running the panel in `panel`."""

from sintbench.judges.panel import (
    ATTEMPTS,
    MAX_TOKENS,
    PanelResult,
    PoemToJudge,
    Verdict,
    default_panel,
    judge_max_tokens,
    judge_poem,
    judge_poems,
)
from sintbench.judges.rubric import (
    DIMENSION_KEYS,
    DIMENSIONS,
    MAX_POEM_CHARS,
    PROMPT_VERSION,
    Dimension,
    JudgeError,
    Score,
    parse_verdict,
    system_prompt,
    user_prompt,
)

__all__ = [
    "ATTEMPTS",
    "DIMENSIONS",
    "DIMENSION_KEYS",
    "MAX_POEM_CHARS",
    "MAX_TOKENS",
    "PROMPT_VERSION",
    "Dimension",
    "JudgeError",
    "PanelResult",
    "PoemToJudge",
    "Score",
    "Verdict",
    "default_panel",
    "judge_max_tokens",
    "judge_poem",
    "judge_poems",
    "parse_verdict",
    "system_prompt",
    "user_prompt",
]
