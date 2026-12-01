"""Label scraped poems with one cheap LLM call each: is it a real surprise poem, for whom, and how hard does it tease.

The judges need a roast level per poem (`PoemToJudge.roast_level`); scraped poems have no instruction, so we read the
level off the poem. The same call catches what the rule filters let through: forum chat around a poem, and poems
*about* Sinterklaas rather than poems that go with a gift.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from sintbench.llm import complete
from sintbench.paths import CACHE_DIR

LABEL_MODEL = "claude-sonnet-4-6"
"""Default for gateway labelling; any chat model on the gateway works (`--model`)."""
LABEL_CACHE_DIR = CACHE_DIR / "label"
MAX_TOKENS = 400

SYSTEM = """You label Dutch Sinterklaas poems for a research dataset. Answer with JSON only, no other text."""

USER = """Here is a text scraped from a Dutch website. Label it.

- "surprise_poem": true if the text is a Sinterklaas poem written for a specific recipient, the kind that goes with a
  gift or surprise on 5 December (it may address the recipient directly or talk about them). false for a poem about
  Sinterklaas in general, a story, a song, or a text that is mostly chat or instructions.
- "clean": true if the text is only the poem; false if it still contains forum chat, an introduction or comments
  around the poem.
- "recipient": the recipient's first name or description as written ("Dorine", "mijn moeder"), or null.
- "relation": the recipient's relation to the writer in one Dutch word ("moeder", "collega", "vriendin"), or null.
- "roast_level": how hard the poem teases the recipient, 0-3. 0 = child-friendly and only kind; 1 = light teasing;
  2 = clear teasing about habits and failings; 3 = a proper roast, sharp and daring.

Answer as {{"surprise_poem": bool, "clean": bool, "recipient": str|null, "relation": str|null, "roast_level": int}}.

Text:
<<<
{poem}
>>>"""


class LabelError(ValueError):
    """The answer or label file holds no usable label."""


@dataclass(frozen=True)
class Label:
    """LLM or hand-made label for one scraped poem; `model` is whoever made it."""

    surprise_poem: bool
    clean: bool
    recipient: str | None
    relation: str | None
    roast_level: int
    model: str


def parse_label(text: str, model: str) -> Label:
    """Read the first JSON object in an answer, tolerating text around it; raises LabelError if unusable."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise LabelError(f"no JSON object in answer: {text[:200]!r}")
    try:
        raw = json.loads(match.group(0))
        roast = int(raw["roast_level"])
        if not 0 <= roast <= 3:
            raise ValueError(f"roast_level {roast} out of range")
        return Label(
            surprise_poem=bool(raw["surprise_poem"]),
            clean=bool(raw["clean"]),
            recipient=raw.get("recipient") or None,
            relation=raw.get("relation") or None,
            roast_level=roast,
            model=model,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise LabelError(f"unusable label: {error}") from error


def label_poem(text: str, model: str = LABEL_MODEL) -> Label:
    """One LLM call, cached in `LABEL_CACHE_DIR`; raises LabelError on an unusable answer."""
    completion = complete(model, SYSTEM, USER.format(poem=text), max_tokens=MAX_TOKENS, cache_dir=LABEL_CACHE_DIR)
    return parse_label(completion.text, model)


def load_label_file(path: Path, labeller: str) -> dict[str, Label]:
    """Read labels made outside the gateway (by hand, or by an assistant reading the poems).

    One JSON object per line with the poem's "id" and the same fields as an LLM answer. `labeller` is recorded as the
    label's model.
    """
    labels = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            labels[raw.pop("id")] = parse_label(json.dumps(raw), labeller)
        except (ValueError, KeyError) as error:
            raise LabelError(f"{path}:{number}: {error}") from error
    return labels
