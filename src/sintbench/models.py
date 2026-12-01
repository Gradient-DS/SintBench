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
    """Name on the LiteLLM gateway, or `provider:name` to call the provider directly (`sintbench.llm.providers`)."""
    provider: str
    """Model family, used to keep judges from scoring their own family."""
    group: str = ""
    price: Price | None = None
    """Only for models the gateway has no price for, which includes every model called directly."""
    max_tokens: int | None = None
    """Judges only: output cap per verdict, reasoning included, for judges that think longer than the default allows."""


@dataclass(frozen=True)
class Lineup:
    """The contestants and judges of a run."""

    contestants: tuple[Model, ...]
    judges: tuple[Model, ...]


def _model(raw: dict) -> Model:
    price = raw.pop("price", None)
    return Model(**raw, price=Price(**price) if price else None)


def load_lineup(path: Path = MODELS_PATH) -> Lineup:
    """Read the lineup from `benchmark/models.yaml`, or another file of the same shape."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Lineup(
        contestants=tuple(_model(m) for m in data["contestants"]),
        judges=tuple(_model(m) for m in data["judges"]),
    )
