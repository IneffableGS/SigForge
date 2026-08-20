from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource


def _clamp_size(size: Decimal | None) -> Decimal:
    if size is None:
        return Decimal("0.01")
    return max(Decimal("0.01"), min(Decimal("0.10"), size))


def _pct(bps: Decimal | None, fallback: Decimal) -> Decimal:
    if bps is None:
        return fallback
    return bps / Decimal("10000")


def strategy_decision_to_intent(
    decision: StrategyDecision,
    *,
    symbol: str,
    intent_source: IntentSource | None = None,
    correlation_id: str | None = None,
) -> TradeIntent | None:
    """Map an OPEN StrategyDecision into a TradeIntent with full metadata.

    HOLD/REJECT produce None (never a candidate-less or unexplained intent).
    """
    if decision.action not in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT):
        return None
    intent_type = (
        IntentType.OPEN_LONG
        if decision.action == StrategyAction.OPEN_LONG
        else IntentType.OPEN_SHORT
    )
    entry = EntrySpec(
        type="limit",
        price=decision.entry_price_basis,
        size_pct_equity=_clamp_size(decision.position_size),
    )
    exit_ = ExitSpec(
        stop_loss_pct=_pct(decision.stop_distance_bps, Decimal("0.02")),
        take_profit_pct=_pct(decision.take_profit_bps, Decimal("0.06")),
    )
    return TradeIntent(
        intent_id=f"strategy-{uuid4().hex[:12]}",
        symbol=symbol,
        intent_type=intent_type,
        intent_source=intent_source,
        correlation_id=correlation_id,
        alpha_ref=decision.evidence_id,
        signal_ref=decision.candidate_id,
        confidence=float(decision.confidence or Decimal("0.5")),
        entry=entry,
        exit=exit_,
        valid_until=decision.expiry,
        agent_votes={},
        dissent=[],
        thesis_summary=decision.decision_reason or decision.entry_reason or "strategy decision",
        leverage=decision.leverage,
        strategy_source={
            "candidate_id": decision.candidate_id,
            "evidence_id": decision.evidence_id,
            "model_version": decision.model_version,
            "feature_version": decision.feature_version,
            "expected_net_edge_bps": (
                str(decision.expected_net_edge_bps)
                if decision.expected_net_edge_bps is not None
                else None
            ),
            "net_edge_ci_low_bps": (
                str(decision.net_edge_ci_low_bps)
                if decision.net_edge_ci_low_bps is not None
                else None
            ),
            "regime": decision.regime,
            "horizon": decision.horizon,
        },
    )
