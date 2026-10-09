"""Wave F1: Alpha Signal Runtime Bridge.

Advisory adapter that converts governed research alpha signals (S26-S30) into
AlphaGate-compatible inputs with an ``alpha_ref`` binding. Fail-closed: signals
outside the requested symbol/regime are filtered; an edge is NEVER invented
(None means the gate must supply a policy edge). Additive - the decision path
defaults are untouched when no signals are provided.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaSignalInput:
    alpha_ref: str
    symbol: str
    horizon: int
    expected_edge_bps: float | None
    composite_factor_score: float | None
    regime: str
    source: str
    evidence_fingerprints: dict[str, str]
    model_id: str
    hypothesis_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "symbol": self.symbol,
            "horizon": int(self.horizon),
            "expected_edge_bps": self.expected_edge_bps,
            "composite_factor_score": self.composite_factor_score,
            "regime": self.regime,
            "source": self.source,
            "evidence_fingerprints": dict(self.evidence_fingerprints),
            "model_id": self.model_id,
            "hypothesis_id": self.hypothesis_id,
        }


@dataclass(frozen=True)
class AlphaGateInputs:
    alpha_ref: str
    edge_bps: float | None
    factor_score: float | None
    regime: str
    symbol: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "edge_bps": self.edge_bps,
            "factor_score": self.factor_score,
            "regime": self.regime,
            "symbol": self.symbol,
        }


class AlphaSignalRuntimeBridge:
    """Convert AlphaSignalInput list into gate-ready inputs (read-only)."""

    def from_orderbook_signal(
        self,
        signal: Any,
        *,
        horizon: int,
        model_id: str = "",
    ) -> AlphaSignalInput:
        # AC-03: fail-closed - missing symbol/hypothesis never silently defaults.
        symbol = getattr(signal, "symbol", "") or ""
        if not symbol:
            raise ValueError("AlphaSignalRuntimeBridge: signal symbol missing (fail-closed)")
        hypothesis_id = getattr(signal, "hypothesis_id", "") or ""
        if not hypothesis_id:
            raise ValueError("AlphaSignalRuntimeBridge: hypothesis_id missing (fail-closed)")
        return AlphaSignalInput(
            alpha_ref=f"ob_{hypothesis_id}_{symbol.replace('/', '_')}_{int(horizon)}",
            symbol=symbol,
            horizon=int(horizon),
            expected_edge_bps=None,  # never invented
            composite_factor_score=getattr(signal, "composite_score", None),
            regime="",  # resolved by the caller via regime context
            source="orderbook",
            evidence_fingerprints={},
            model_id=model_id,
            hypothesis_id=hypothesis_id,
        )

    def gate_inputs(
        self,
        alpha_signals: list[AlphaSignalInput],
        *,
        symbol: str,
        regime: str,
    ) -> list[AlphaGateInputs]:
        out: list[AlphaGateInputs] = []
        for signal in alpha_signals:
            if signal.symbol != symbol:
                continue
            if regime and signal.regime and signal.regime != regime:
                continue
            out.append(
                AlphaGateInputs(
                    alpha_ref=signal.alpha_ref,
                    edge_bps=signal.expected_edge_bps,
                    factor_score=signal.composite_factor_score,
                    regime=regime,
                    symbol=symbol,
                )
            )
        return out
