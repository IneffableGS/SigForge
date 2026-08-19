from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProductionEdge:
    """Certified production edge with explicit direction and provenance."""

    direction: str
    edge_bps: float
    provenance: dict[str, Any]

    def __post_init__(self) -> None:
        if self.direction not in {"long", "short"}:
            raise ValueError("direction must be long or short")
        if not math.isfinite(float(self.edge_bps)):
            raise ValueError("edge_bps must be finite")


def resolve_production_edge(
    *,
    mode: str,
    authority_edge: ProductionEdge | None,
    heuristic_direction: float | None,
    heuristic_confidence: float | None,
) -> ProductionEdge | None:
    """Resolve the edge used for authorization.

    Production live has no heuristic fallback: only an authority-provided
    measured edge may authorize. Paper/research/shadow remains handled by the
    existing gate.py path and returns None from this helper.
    """

    normalized_mode = (mode or "paper").strip().lower()
    if normalized_mode == "live":
        return authority_edge
    return None

