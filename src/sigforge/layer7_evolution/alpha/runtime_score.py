"""Wave G2: AlphaRuntimeScoreAdapter (advisory, fail-closed).

Converts bridge gate inputs into an advisory composite score and filters
gate-ready signals. Never enters the default AlphaGate path - shadow/advisory
only; no inputs -> empty (fail-closed).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaRuntimeScore:
    alpha_ref: str
    edge_bps: float | None
    factor_score: float | None
    regime_weight: float
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "edge_bps": self.edge_bps,
            "factor_score": self.factor_score,
            "regime_weight": self.regime_weight,
            "score": self.score,
        }


class AlphaRuntimeScoreAdapter:
    def gate_ready(self, alpha_inputs: list[Any]) -> list[Any]:
        """Signals with an explicit edge (fail-closed: no invented edges)."""
        return [i for i in alpha_inputs if i.expected_edge_bps is not None]

    def composite_score(
        self,
        alpha_inputs: list[Any],
        *,
        regime_weight: float = 1.0,
    ) -> list[dict[str, Any]]:
        if not alpha_inputs:
            return []
        out: list[dict[str, Any]] = []
        for signal in alpha_inputs:
            edge = signal.expected_edge_bps
            factor = signal.composite_factor_score
            score = (edge if edge is not None else 0.0) * regime_weight + (
                factor if factor is not None else 0.0
            )
            out.append(
                AlphaRuntimeScore(
                    alpha_ref=signal.alpha_ref,
                    edge_bps=edge,
                    factor_score=factor,
                    regime_weight=round(regime_weight, 4),
                    score=round(score, 4),
                ).to_dict()
            )
        return out
