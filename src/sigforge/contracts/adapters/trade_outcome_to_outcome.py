from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from sigforge.contracts.outcome import Outcome
from sigforge.layer7_evolution.schema import TradeOutcome


def to_outcome(trade_outcome: TradeOutcome) -> Outcome:
    """Map a layer-seven trade outcome into the spine contract."""
    # Best-effort quality fields if present on extended payloads / metadata
    meta = getattr(trade_outcome, "model_extra", None) or {}
    if not isinstance(meta, dict):
        meta = {}
    return Outcome(
        outcome_id=str(uuid4()),
        correlation_id=trade_outcome.trace_id,
        pnl_usdt=trade_outcome.pnl_usdt,
        pnl_pct=Decimal(str(trade_outcome.pnl_pct)),
        success=trade_outcome.success,
        message=trade_outcome.message,
        market_regime=trade_outcome.regime,
        prediction_accuracy=_opt_float(trade_outcome, meta, "prediction_accuracy"),
        alpha_quality=_opt_float(trade_outcome, meta, "alpha_quality"),
        risk_decision_quality=_opt_float(trade_outcome, meta, "risk_decision_quality"),
        execution_quality=_opt_float(trade_outcome, meta, "execution_quality"),
    )


def _opt_float(obj: object, meta: dict, name: str) -> float | None:
    val = getattr(obj, name, None)
    if val is None:
        val = meta.get(name)
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def from_outcome(
    outcome: Outcome,
    *,
    symbol: str = "",
    side: str = "long",
    agent_votes: dict | None = None,
) -> TradeOutcome:
    """Map supported outcome fields back to the legacy layer-seven type."""
    return TradeOutcome(
        trace_id=outcome.correlation_id or outcome.outcome_id,
        symbol=symbol,
        success=bool(outcome.success),
        side=side,
        pnl_usdt=outcome.pnl_usdt,
        pnl_pct=float(outcome.pnl_pct) if outcome.pnl_pct is not None else 0.0,
        agent_votes=agent_votes or {},
        regime=outcome.market_regime,
        message=outcome.message,
    )
