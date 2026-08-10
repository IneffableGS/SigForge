"""Wave F3: regime v2 shadow context (advisory, default OFF).

Produces an advisory regime context from regime_engine_v2 when explicitly
enabled. Alpha weighting is fail-closed: without a shadow context no weights
are produced. Never changes routing or decision semantics by itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RegimeShadowContext:
    dominant_regime: str
    regime_probability: dict[str, float]
    confidence: float
    source: str = "regime_engine_v2"
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "dominant_regime": self.dominant_regime,
            "regime_probability": dict(self.regime_probability),
            "confidence": float(self.confidence),
            "source": self.source,
            "enabled": self.enabled,
        }


def build_regime_shadow(snapshot: Any, *, enabled: bool = False) -> RegimeShadowContext | None:
    """Advisory regime context; None when disabled (default behavior unchanged)."""
    if not enabled:
        return None
    from sigforge.layer2_forecast.regime_engine_v2 import (
        detect_regime_with_probability,
    )

    assessment = detect_regime_with_probability(snapshot)
    return RegimeShadowContext(
        dominant_regime=assessment.dominant_regime,
        regime_probability=dict(assessment.regime_probability),
        confidence=float(assessment.confidence),
    )


def apply_regime_alpha_weights(
    alpha_inputs: list[Any],
    *,
    shadow: RegimeShadowContext | None,
) -> list[dict[str, Any]]:
    """Advisory regime weighting; empty when no shadow (fail-closed)."""
    if shadow is None:
        return []
    weight = shadow.regime_probability.get(shadow.dominant_regime, 0.0)
    out: list[dict[str, Any]] = []
    for signal in alpha_inputs:
        if signal.regime and signal.regime != shadow.dominant_regime:
            continue
        out.append(
            {
                "alpha_ref": signal.alpha_ref,
                "edge_bps": signal.expected_edge_bps,
                "factor_score": signal.composite_factor_score,
                "regime": shadow.dominant_regime,
                "regime_weight": round(weight, 4),
            }
        )
    return out
