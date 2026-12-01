"""The model lineup for a run: contestants that write poems and judges that score them (`benchmark/models.yaml`)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from sintbench.paths import MODELS_PATH


@dataclass(frozen=True)
class Price:
    """A model's price for input and output tokens."""

    input: float
    output: float
    """Dollars per million tokens."""

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        """Dollars for these token counts."""
        return (prompt_tokens * self.input + completion_tokens * self.output) / 1_000_000


@dataclass(frozen=True)
class Model:
    """A contestant or judge, as configured in `benchmark/models.yaml`."""

    name: str
    """Model name; `provider:name` calls that provider directly (see docs/running.md)."""
    provider: str
    """Model family, used to keep judges from scoring their own family."""
    group: str = ""
    price: Price | None = None
    """Overrides the gateway's price; needed for directly called models."""
    max_tokens: int | None = None
    """Output cap per poem or verdict, reasoning included, for a model that needs more than the default."""


@dataclass(frozen=True)
class Lineup:
    """The contestants and judges of a run."""

    contestants: tuple[Model, ...]
    judges: tuple[Model, ...]


def parse_model(raw: dict) -> Model:
    """A model from its record in `benchmark/models.yaml` or in a run's `run.json`."""
    raw = dict(raw)
    price = raw.pop("price", None)
    return Model(**raw, price=Price(**price) if price else None)


def load_lineup(path: Path = MODELS_PATH) -> Lineup:
    """Read the lineup from `benchmark/models.yaml`, or another file of the same shape."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Lineup(
        contestants=tuple(parse_model(m) for m in data["contestants"]),
        judges=tuple(parse_model(m) for m in data["judges"]),
    )
