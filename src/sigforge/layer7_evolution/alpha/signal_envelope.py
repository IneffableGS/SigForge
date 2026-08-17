from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaSignal:
    """Provider-owned pre-validation signal.

    This type deliberately has no certified, measured_edge_bps, ci_low, or
    evidence_fingerprints field. Providers must not produce AlphaEvidence.
    """

    alpha_ref: str
    provider_id: str
    strategy_id: str
    symbol: str
    horizon: int
    timestamp: str
    direction: str | None
    confidence: float | None
    predicted_edge_bps: float | None
    factors: dict[str, float]
    factor_ids: tuple[str, ...]
    data_provenance: dict[str, Any]
    produced_at: str
    hypothesis_id: str = ""
    model_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "provider_id": self.provider_id,
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "horizon": self.horizon,
            "timestamp": self.timestamp,
            "direction": self.direction,
            "confidence": self.confidence,
            "predicted_edge_bps": self.predicted_edge_bps,
            "factors": dict(self.factors),
            "factor_ids": list(self.factor_ids),
            "data_provenance": dict(self.data_provenance),
            "produced_at": self.produced_at,
            "hypothesis_id": self.hypothesis_id,
            "model_id": self.model_id,
        }
