"""Post-trade closure: reconciliation record + strategy outcome to EvaluationLedger.

Fill truth stays in Repository/OMS (never duplicated here). This module only
records the terminal execution meaning after a successful fill. It is never a
certification authority and never generates AlphaEvidence.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent

logger = logging.getLogger(__name__)


def _decision_ledger(app: Any):
    return getattr(app, "decision_ledger", None)


def _ledger_has_reconciliation(ledger: Any, correlation_id: str, order_id: str) -> bool:
    """True when this (trace, order) already has its RECONCILIATION row."""
    for row in ledger.get_chain(correlation_id):
        if row.get("stage") != "RECONCILIATION":
            continue
        payload = row.get("payload") or {}
        if payload.get("order_id") == order_id:
            return True
    return False


def record_post_trade_closure(
    app: Any,
    *,
    correlation_id: str,
    intent: TradeIntent,
    order: OrderResult,
    reconciliation_status: str = "PASS",
    evaluation_kind: str = "strategy_outcome",
    evaluation_ledger: Any | None = None,
) -> dict:
    """Append RECONCILIATION (DecisionLedger) and strategy_outcome
    (EvaluationLedger) after a successful fill.

    ``evaluation_ledger`` lets a caller that already owns the wired
    ``EvaluationLedger`` reuse it instead of re-deriving the path from
    ``app.data_dir``; the derivation stays the default for existing callers.

    The closure is recorded at most once per ``(correlation_id, order_id)``: the
    canonical ingress (auto-executed fills) and the human-confirm entry both
    reach here, and a duplicated ``strategy_outcome`` row would corrupt the
    Evaluation ledger. Idempotency is keyed on the persisted RECONCILIATION row
    exactly like ``ensure_outcome_published`` keys on the OUTCOME row.
    """
    if order is None or not order.success:
        return {"status": "SKIPPED", "reason": "order not successful"}
    if intent is None:
        return {"status": "SKIPPED", "reason": "intent missing"}

    order_ref = order.order_id or order.client_order_id or ""
    ledger = _decision_ledger(app)
    if ledger is not None:
        try:
            if _ledger_has_reconciliation(ledger, correlation_id, order_ref):
                return {"status": "ALREADY_RECORDED", "order_id": order_ref}
        except Exception:  # noqa: BLE001 - unreadable ledger must not block trading
            logger.exception("reconciliation ledger read failed trace=%s", correlation_id)
    strategy_source = intent.strategy_source or {}
    provenance = intent.decision_provenance
    # A canonical decision→intent adapter intent carries no ``strategy_source``: its candidate
    # identity is the canonical DecisionProvenance. Prefer the legacy carrier so
    # every existing caller keeps its exact payload, then fall back.
    candidate_id = strategy_source.get("candidate_id") or (
        getattr(provenance, "candidate_id", None) if provenance is not None else None
    )
    payload: dict[str, Any] = {
        "trace_id": correlation_id,
        "intent_id": intent.intent_id,
        "candidate_id": candidate_id,
        "strategy_id": candidate_id,
        "order_id": order_ref,
        "exchange_order_id": order.exchange_order_id,
        "fill_id": order.internal_order_id,
        "reconciliation_status": reconciliation_status,
        "experiment_id": strategy_source.get("experiment_id"),
    }

    decision_recorded = False
    if ledger is not None:
        try:
            ledger.append(
                correlation_id=correlation_id,
                stage="RECONCILIATION",
                ref_id=order_ref,
                payload=payload,
            )
            decision_recorded = True
        except Exception:  # noqa: BLE001 - never block trading on ledger write
            logger.exception("reconciliation ledger append failed trace=%s", correlation_id)

    from sigforge.layer7_evolution.ledger import EvaluationLedger

    evaluation_recorded = False
    try:
        evaluation = evaluation_ledger
        if evaluation is None:
            evaluation = EvaluationLedger(
                Path(getattr(app, "data_dir", "data")) / "sigforge_evaluation.db"
            )
        evaluation.append(
            trace_id=correlation_id,
            symbol=intent.symbol,
            kind=evaluation_kind,
            payload={
                **payload,
                "realized_pnl": None,
                "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
        evaluation_recorded = True
    except Exception:  # noqa: BLE001 - never block trading on ledger write
        logger.exception("evaluation ledger append failed trace=%s", correlation_id)

    if decision_recorded and evaluation_recorded:
        status = "RECORDED"
    elif decision_recorded or evaluation_recorded:
        status = "RECORDED_PARTIAL"
    else:
        status = "FAILED"
    return {
        "status": status,
        "reconciliation": reconciliation_status,
        "decision_ledger": decision_recorded,
        "evaluation_ledger": evaluation_recorded,
    }
