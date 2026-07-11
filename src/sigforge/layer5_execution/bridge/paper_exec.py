from __future__ import annotations

from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine, IntentStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _size_pct_equity(intent_payload: dict) -> float:
    if "size_pct_equity" in intent_payload:
        return float(intent_payload["size_pct_equity"])
    if "size" in intent_payload:
        return float(intent_payload["size"])
    return 0.0


def execute_paper_intent(
    bridge: SignalBridge,
    *,
    intent_payload: dict,
    fill_price: float,
    amount: float,
    auto_confirm: bool = True,
    fee_usdt: float = 0.0,
    evaluation_ledger: EvaluationLedger | None = None,
) -> dict:
    """Insert paper intent; if auto_confirm, insert_fill(engine=paper) and mark consumed."""
    metadata = dict(intent_payload.get("metadata") or {})
    metadata.setdefault("expected_price", fill_price)
    metadata.setdefault("signal_price", metadata["expected_price"])
    intent_id = bridge.insert_intent(
        trace_id=str(intent_payload["trace_id"]),
        symbol=str(intent_payload["symbol"]),
        intent_type=str(intent_payload["intent_type"]),
        side=str(intent_payload["side"]),
        size_pct_equity=_size_pct_equity(intent_payload),
        confidence=float(intent_payload["confidence"]),
        regime=str(intent_payload["regime"]),
        expected_edge_bps=float(intent_payload["expected_edge_bps"]),
        engine_target=EngineTarget.PAPER,
        metadata=metadata,
        stop_loss_pct=intent_payload.get("stop_loss_pct"),
        take_profit_pct=intent_payload.get("take_profit_pct"),
        market_type=str(intent_payload.get("market_type", "swap")),
        status=IntentStatus.PENDING,
    )

    if not auto_confirm:
        return {"intent_id": intent_id, "status": IntentStatus.PENDING}

    fill_id = bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id=str(intent_payload["trace_id"]),
        engine=FillEngine.PAPER,
        fill_price=fill_price,
        amount=amount,
        fee_usdt=fee_usdt,
        slippage_bps=0.0,
        success=True,
    )

    bridge.consume(intent_id)
    if evaluation_ledger is not None:
        FillIngestService(bridge, evaluation_ledger).ingest_pending()

    return {
        "intent_id": intent_id,
        "fill_id": fill_id,
        "status": "filled",
    }
