"""M3: post-fill reconciliation placement after a successful strategy fill.

Fill truth stays in Repository/OMS (never duplicated here). This module only
records the terminal reconciliation meaning after a successful fill. It is
never a certification authority and never generates AlphaEvidence.
"""

from __future__ import annotations

import logging
from typing import Any

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent

logger = logging.getLogger(__name__)


def _decision_ledger(app: Any):
    return getattr(app, "decision_ledger", None)


def record_post_trade_closure(
    app: Any,
    *,
    correlation_id: str,
    intent: TradeIntent,
    order: OrderResult,
    reconciliation_status: str = "PASS",
) -> dict:
    """Append RECONCILIATION (DecisionLedger) after a successful fill."""
    if order is None or not order.success:
        return {"status": "SKIPPED", "reason": "order not successful"}
    if intent is None:
        return {"status": "SKIPPED", "reason": "intent missing"}

    order_ref = order.order_id or order.client_order_id or ""
    strategy_source = intent.strategy_source or {}
    payload: dict[str, Any] = {
        "trace_id": correlation_id,
        "intent_id": intent.intent_id,
        "candidate_id": strategy_source.get("candidate_id"),
        "strategy_id": strategy_source.get("candidate_id"),
        "order_id": order_ref,
        "exchange_order_id": order.exchange_order_id,
        "fill_id": order.internal_order_id,
        "reconciliation_status": reconciliation_status,
    }

    ledger = _decision_ledger(app)
    if ledger is None:
        return {"status": "SKIPPED", "reason": "decision ledger unavailable"}
    try:
        ledger.append(
            correlation_id=correlation_id,
            stage="RECONCILIATION",
            ref_id=order_ref,
            payload=payload,
        )
    except Exception:  # noqa: BLE001
        logger.exception("reconciliation ledger append failed trace=%s", correlation_id)
        return {"status": "FAILED", "reconciliation": reconciliation_status}
    return {"status": "RECORDED", "reconciliation": reconciliation_status}
