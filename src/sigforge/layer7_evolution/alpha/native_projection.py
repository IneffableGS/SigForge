"""Project Native OMS fills to EvaluationLedger live_alpha (promotion samples)."""

from __future__ import annotations

import json
import sqlite3

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.layer7_evolution.ledger import EvaluationLedger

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
) -> bool:
    """Append one Native fill sample to live_alpha when eligible. Returns True if written."""
    effective_mode = mode
    venue = "unknown"
    if trading_context is not None:
        effective_mode = trading_context.mode.value
        venue = trading_context.venue

    if effective_mode not in PROMOTION_MODES:
        return False
    if not fill_id or not order.success:
        return False
    if live_alpha_has_fill_id(ledger, fill_id):
        return False

    payload = {
        "alpha_bps": 0.0,
        "fill_id": fill_id,
        "outcome_id": resolve_outcome_id(fill_id),
        "correlation_id": trace_id,
        "mode": effective_mode,
        "venue": venue,
        "fill_price": float(order.fill_price or 0),
        "amount": float(order.amount or 0),
        "fee_usdt": 0.0,
        "engine": "native",
        "success": True,
        "oms_fill": True,
        "side": intent.intent_type.value,
        "agent_votes": intent.agent_votes or {},
    }
    if order.fill_price and order.amount:
        notional = float(order.fill_price) * float(order.amount)
        if notional > 0:
            payload["alpha_bps"] = 0.0

    ledger.append(
        trace_id=trace_id,
        symbol=symbol,
        kind="live_alpha",
        regime=regime,
        payload=payload,
    )
    return True
