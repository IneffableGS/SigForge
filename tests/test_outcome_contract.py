"""Outcome minimum write obligations (R-P2-1) for paper/eval bridge paths."""

from decimal import Decimal

from sigforge.application.outcome import build_outcome
from sigforge.application.trade_service import _record_order_decisions
from sigforge.application.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.outcome import Outcome
from sigforge.layer7_evolution.schema import TradeOutcome
from sigforge.persistence.decision_ledger import DecisionLedger


def _assert_outcome_meets_min_write(outcome: Outcome) -> None:
    has_result = outcome.success is not None or outcome.pnl_usdt is not None or outcome.pnl_pct is not None
    has_trace = bool(outcome.correlation_id) or bool(outcome.intent_id)
    assert has_result, "Outcome must set success or at least one pnl_* field"
    assert has_trace, "Outcome must set correlation_id or intent_id"
    assert "market_regime" in outcome.model_fields_set or outcome.market_regime == ""
    dumped = outcome.model_dump(mode="json")
    assert "market_regime" in dumped


def _intent() -> TradeIntent:
    from datetime import datetime, timezone

    return TradeIntent(
        intent_id="intent-paper-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="paper bridge",
    )


def test_outcome_min_fields_on_paper_bridge(tmp_path):
    trade_outcome = TradeOutcome(
        trace_id="trace-paper-1",
        symbol="BTC/USDT",
        success=True,
        pnl_pct=0.0,
        regime="",
        message="filled",
    )
    adapter_outcome = to_outcome(trade_outcome)
    _assert_outcome_meets_min_write(adapter_outcome)
    assert adapter_outcome.market_regime == ""
    assert adapter_outcome.correlation_id == "trace-paper-1"
    assert adapter_outcome.success is True
    assert adapter_outcome.pnl_pct == Decimal("0")

    intent = _intent()
    order = OrderResult(success=True, order_id="order-paper-1", message="filled")
    bridged = to_outcome(build_outcome("trace-paper-2", intent, order, regime=""))
    bridged = bridged.model_copy(
        update={
            "intent_id": intent.intent_id,
            "order_id": order.order_id,
        }
    )
    _assert_outcome_meets_min_write(bridged)
    assert bridged.market_regime == ""

    ledger = DecisionLedger(tmp_path / "outcome_bridge.db")
    _record_order_decisions(
        ledger,
        correlation_id="trace-paper-3",
        intent=intent,
        order=order,
        regime="",
        outcome_present=True,
    )
    outcome_payload = ledger.get_chain("trace-paper-3")[-1]["payload"]
    ledger_outcome = Outcome.model_validate(outcome_payload)
    _assert_outcome_meets_min_write(ledger_outcome)
    assert ledger_outcome.intent_id == intent.intent_id
    assert ledger_outcome.market_regime == ""
