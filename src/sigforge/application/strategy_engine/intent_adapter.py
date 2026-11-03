from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource


def strategy_decision_to_intent(
    decision: StrategyDecision,
    *,
    symbol: str,
    intent_source: IntentSource | None = None,
    correlation_id: str | None = None,
    certification_decision_fingerprint: str | None = None,
) -> TradeIntent | None:
    """Map an OPEN StrategyDecision into a TradeIntent with full metadata.

    HOLD/REJECT produce None (never a candidate-less or unexplained intent).
    """
    # The legacy helper is intentionally not a decision→intent adapter producer.  Prevent callers
    # from laundering an unverified decision through the canonical source enum.
    if intent_source == IntentSource.STRATEGY_DECISION:
        return None
    if decision.action not in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT):
        return None
    if (
        decision.position_size is None
        or decision.risk_budget_pct is None
        or decision.stop_distance_pct is None
        or decision.take_profit_pct is None
    ):
        # FAIL-CLOSED: no silent size/stop/take defaults; an OPEN decision must
        # carry the complete risk-budget exit contract.
        return None
    intent_type = (
        IntentType.OPEN_LONG
        if decision.action == StrategyAction.OPEN_LONG
        else IntentType.OPEN_SHORT
    )
    entry = EntrySpec(
        type="market",
        price=None,
        # Alpha entries are next-bar-open MARKET orders: the venue fill price
        # is resolved at execution time (confirm_price), never a model
        # probability. risk_budget_pct is carried for provenance; the operative
        # position fraction is size_pct_equity (= risk_budget_pct / stop_pct).
        # When the engine computed a risk-budget notional
        # (equity * risk_pct / stop_pct), carry it through so the OMS sizer
        # uses fixed-notional sizing instead of dropping the risk budget.
        size_pct_equity=max(Decimal("0.01"), min(decision.position_size, Decimal("0.10"))),
        notional_usdt=decision.notional_usdt,
        risk_budget_pct=decision.risk_budget_pct,
    )
    exit_ = ExitSpec(
        stop_loss_pct=decision.stop_distance_pct,
        take_profit_pct=decision.take_profit_pct,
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
            "strategy_id": decision.strategy_id,
            "certification_id": decision.certification_id,
            "certification_decision_fingerprint": (
                certification_decision_fingerprint
                if certification_decision_fingerprint is not None
                else None
            ),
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
