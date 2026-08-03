"""Project Native OMS fills to EvaluationLedger live_alpha via Outcome (promotion samples)."""

from __future__ import annotations

import json
import sqlite3

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.schema import TradeOutcome

PROMOTION_MODES = frozenset({TradingMode.TESTNET.value, TradingMode.LIVE.value})


def live_alpha_has_fill_id(ledger: EvaluationLedger, fill_id: str) -> bool:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            "SELECT payload FROM evaluation_entries WHERE kind = 'live_alpha'"
        ).fetchall()
    for (payload_json,) in rows:
        payload = json.loads(payload_json)
        if str(payload.get("fill_id")) == str(fill_id):
            return True
    return False


def resolve_outcome_id(fill_id: str) -> str:
    return f"outcome-{fill_id}"


def project_native_outcome_to_live_alpha(
    ledger: EvaluationLedger,
    outcome: TradeOutcome,
    *,
    fill_id: str,
    order: OrderResult,
    trading_context: TradingContext | None,
    mode: str,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> bool:
    """Outcome → EvaluationLedger projection for Native promotion samples.

    ``regime_probability`` is written into the ledger payload so offline
    probabilistic optimization can rebuild the full regime distribution.
    It falls back to the value already carried by the TradeOutcome when the
    caller did not pass it explicitly.
    """
    effective_mode = mode
    venue = "unknown"
    if trading_context is not None:
        effective_mode = trading_context.mode.value
        venue = trading_context.venue

    if effective_mode not in PROMOTION_MODES:
        return False
    if not fill_id or not order.success or not outcome.success:
        return False
    if live_alpha_has_fill_id(ledger, fill_id):
        return False

    correlation_id = outcome.trace_id
    if regime_probability is None:
        regime_probability = outcome.regime_probability
    payload = {
        "alpha_bps": 0.0,
        "fill_id": fill_id,
        "outcome_id": resolve_outcome_id(fill_id),
        "correlation_id": correlation_id,
        "mode": effective_mode,
        "venue": venue,
        "fill_price": float(order.fill_price or 0),
        "amount": float(order.amount or 0),
        "fee_usdt": 0.0,
        "engine": "native",
        "success": True,
        "oms_fill": True,
        "side": outcome.side,
        "agent_votes": outcome.agent_votes or {},
        "regime_probability": regime_probability,
    }
    if order.fill_price and order.amount:
        notional = float(order.fill_price) * float(order.amount)
        if notional > 0:
            payload["alpha_bps"] = 0.0

    ledger.append(
        trace_id=correlation_id,
        symbol=outcome.symbol,
        kind="live_alpha",
        regime=regime,
        payload=payload,
    )
    return True


def project_native_fill_to_live_alpha(
    ledger: EvaluationLedger,
    *,
    trace_id: str,
    symbol: str,
    fill_id: str,
    intent: TradeIntent,
    order: OrderResult,
    trading_context: TradingContext | None,
    mode: str,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> bool:
    """Build Outcome from fill, then project to live_alpha (OMS.record_fill → Outcome → Ledger)."""
    from sigforge.application.outcome import build_outcome

    outcome = build_outcome(
        trace_id, intent, order, regime=regime, regime_probability=regime_probability
    )
    return project_native_outcome_to_live_alpha(
        ledger,
        outcome,
        fill_id=fill_id,
        order=order,
        trading_context=trading_context,
        mode=mode,
        regime=regime,
        regime_probability=regime_probability,
    )
