"""Experimental signal -> strategy -> StrategyDecision-shaped decision (GATE-E1).

The decision is derived from the causal signal, never hardcoded:

    data layer snapshot -> causal feature frame -> signal -> decision

The risk contract is derived as well: ``risk_budget_pct = sl_pct * size_pct``
and confidence is a bounded monotone encoding of the driving feature magnitude.
Confidence is a contract field for provenance, NOT an edge estimate: this
module never claims alpha, never touches certification/candidate/claim-plane
state and never places orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from sigforge.experiments.contracts import (
    ExperimentalMarketDataSnapshot,
    ExperimentalStrategyDefinition,
    canonical_fingerprint,
    sha256_hex,
)
from sigforge.experiments.signal import (
    SIGNAL_NAME,
    SIGNAL_VERSION,
    ExperimentalSignal,
    build_experimental_signal,
)

# Frozen experimental strategy parameters (v1). The resulting numbers are
# recorded on every decision, so a decision stays self-describing even if
# these defaults change in a later version.
SIGNAL_SIZE_PCT_EQUITY = Decimal("0.05")
SIGNAL_CONFIDENCE_SCALE = 0.05
SIGNAL_MIN_CONFIDENCE = 0.5
SIGNAL_MAX_CONFIDENCE = 0.99
_CONFIDENCE_QUANTUM = Decimal("0.000001")


@dataclass(frozen=True)
class ExperimentalSignalDecision:
    """One signal-driven experimental decision with full provenance."""

    experiment_id: str
    strategy_id: str
    strategy_version: str
    strategy_fingerprint: str
    market_data_fingerprint: str
    feature_fingerprint: str
    signal_fingerprint: str
    signal_name: str
    signal_version: str
    symbol: str
    timeframe: str
    signal_candle_open_time: int
    signal_candle_close_time: int
    action: Literal["LONG", "SHORT"]
    reason: str
    confidence: Decimal
    size_pct_equity: Decimal
    risk_budget_pct: Decimal
    signal_identity: str = ""
    decision_fingerprint: str = ""

    def _canonical_content(self) -> dict[str, Any]:
        return {
            "strategy_fingerprint": self.strategy_fingerprint,
            "market_data_fingerprint": self.market_data_fingerprint,
            "feature_fingerprint": self.feature_fingerprint,
            "signal_fingerprint": self.signal_fingerprint,
            "signal_candle_open_time": self.signal_candle_open_time,
            "signal_candle_close_time": self.signal_candle_close_time,
            "action": self.action,
            "confidence": self.confidence,
            "size_pct_equity": self.size_pct_equity,
            "risk_budget_pct": self.risk_budget_pct,
            "reason": self.reason,
        }

    def _compute_decision_fingerprint(self) -> str:
        return canonical_fingerprint(self._canonical_content())

    def _compute_signal_identity(self) -> str:
        raw = "|".join(
            [
                self.experiment_id,
                self.strategy_fingerprint,
                self.market_data_fingerprint,
                str(self.signal_candle_close_time),
                self.action,
            ]
        )
        return sha256_hex(raw)

    # -- derived intent risk contract (read by experiments/intent.py) --------
    @property
    def intent_confidence(self) -> Decimal:
        return self.confidence

    @property
    def intent_size_pct_equity(self) -> Decimal:
        return self.size_pct_equity

    @property
    def intent_risk_budget_pct(self) -> Decimal:
        return self.risk_budget_pct

    @property
    def intent_provenance(self) -> dict[str, Any]:
        return {
            "signal_name": self.signal_name,
            "signal_version": self.signal_version,
            "signal_fingerprint": self.signal_fingerprint,
            "feature_fingerprint": self.feature_fingerprint,
            "signal_candle_open_time": self.signal_candle_open_time,
            "signal_candle_close_time": self.signal_candle_close_time,
            "confidence_source": "0.5 + abs(momentum_24)/scale",
        }


@dataclass(frozen=True)
class SignalStrategyEvaluation:
    """Strategy evaluation result: LONG/SHORT/HOLD/NO_DECISION."""

    action: Literal["LONG", "SHORT", "HOLD", "NO_DECISION"]
    reason: str
    signal: ExperimentalSignal | None = None
    decision: ExperimentalSignalDecision | None = None


def derive_confidence(momentum_24: float) -> Decimal:
    """Bounded monotone encoding of |momentum_24| (not an edge estimate)."""
    magnitude = abs(float(momentum_24))
    raw = SIGNAL_MIN_CONFIDENCE + magnitude / SIGNAL_CONFIDENCE_SCALE
    bounded = min(SIGNAL_MAX_CONFIDENCE, raw)
    return Decimal(str(bounded)).quantize(_CONFIDENCE_QUANTUM)


def _no_decision(
    snapshot: ExperimentalMarketDataSnapshot,
) -> SignalStrategyEvaluation:
    if snapshot.quality_status != "READY":
        return SignalStrategyEvaluation(
            action="NO_DECISION",
            reason=f"data not ready: {snapshot.quality_status}: {snapshot.reason}",
        )
    return SignalStrategyEvaluation(
        action="NO_DECISION",
        reason="insufficient closed bars for causal features",
    )


def evaluate_signal_strategy(
    definition: ExperimentalStrategyDefinition,
    snapshot: ExperimentalMarketDataSnapshot,
) -> SignalStrategyEvaluation:
    """Derive one experimental decision from the causal signal."""
    signal = build_experimental_signal(snapshot, signal_name=SIGNAL_NAME)
    if signal is None:
        return _no_decision(snapshot)
    if signal.value == 0:
        return SignalStrategyEvaluation(
            action="HOLD",
            reason=f"no new {SIGNAL_NAME} direction: {signal.reason}",
            signal=signal,
        )

    action: Literal["LONG", "SHORT"] = "LONG" if signal.value > 0 else "SHORT"
    confidence = derive_confidence(signal.momentum_24)
    size_pct_equity = SIGNAL_SIZE_PCT_EQUITY
    risk_budget_pct = definition.sl_pct * size_pct_equity
    decision = ExperimentalSignalDecision(
        experiment_id=definition.experiment_id,
        strategy_id=definition.strategy_id,
        strategy_version=definition.strategy_version,
        strategy_fingerprint=definition.fingerprint(),
        market_data_fingerprint=signal.market_data_fingerprint,
        feature_fingerprint=signal.feature_fingerprint,
        signal_fingerprint=signal.signal_fingerprint,
        signal_name=signal.signal_name,
        signal_version=signal.signal_version,
        symbol=definition.symbol,
        timeframe=definition.timeframe,
        signal_candle_open_time=signal.signal_candle_open_time,
        signal_candle_close_time=signal.signal_candle_close_time,
        action=action,
        reason=signal.reason,
        confidence=confidence,
        size_pct_equity=size_pct_equity,
        risk_budget_pct=risk_budget_pct,
    )
    decision = ExperimentalSignalDecision(
        **{
            **decision.__dict__,
            "signal_identity": decision._compute_signal_identity(),
            "decision_fingerprint": decision._compute_decision_fingerprint(),
        }
    )
    return SignalStrategyEvaluation(
        action=action,
        reason=signal.reason,
        signal=signal,
        decision=decision,
    )
