from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.trade_service import _record_analysis_decisions, _record_order_decisions
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.persistence.decision_ledger import DecisionLedger


def _forecast() -> Forecast:
    return Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("65000"),
        forecast_return=0.03,
        confidence=0.9,
        volatility=0.2,
        risk_score=0.25,
        trend="up",
        horizon=24,
        direction_prob=0.68,
    )


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="intent-1",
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
        thesis_summary="test",
    )


def test_ledger_v0_chain_contains_intent(tmp_path):
    ledger = DecisionLedger(tmp_path / "decision.db")

    entry_id = ledger.append(
        correlation_id="trace-1",
        stage="TRADE_INTENT",
        ref_id="intent-1",
        payload={"intent_id": "intent-1"},
    )

    assert entry_id > 0
    assert ledger.get_chain("trace-1")[0]["stage"] == "TRADE_INTENT"


def test_append_get_chain_preserves_insertion_order(tmp_path):
    ledger = DecisionLedger(tmp_path / "decision.db")
    ledger.append(
        correlation_id="trace-1",
        stage="PREDICTION",
        ref_id="prediction-1",
        payload={"prediction_id": "prediction-1"},
    )
    ledger.append(
        correlation_id="trace-1",
        stage="TRADE_INTENT",
        ref_id="intent-1",
        payload={"intent_id": "intent-1"},
    )

    chain = ledger.get_chain("trace-1")

    assert [entry["stage"] for entry in chain] == ["PREDICTION", "TRADE_INTENT"]
    assert chain[0]["payload"] == {"prediction_id": "prediction-1"}
    assert all(entry["created_at"] for entry in chain)


def test_trade_decision_projection_links_prediction_intent_and_order(tmp_path):
    ledger = DecisionLedger(tmp_path / "decision.db")
    intent = _record_analysis_decisions(
        ledger,
        correlation_id="trace-1",
        forecast=_forecast(),
        intent=_intent(),
    )
    order = OrderResult(success=True, order_id="order-1", message="filled")

    _record_order_decisions(
        ledger,
        correlation_id="trace-1",
        intent=intent,
        order=order,
        regime="trend",
        outcome_present=True,
    )

    chain = ledger.get_chain("trace-1")
    # STRATEGY_DECISION is projected right after TRADE_INTENT (8076cf6).
    assert [entry["stage"] for entry in chain] == [
        "PREDICTION",
        "TRADE_INTENT",
        "STRATEGY_DECISION",
        "ORDER_RESULT",
        "OUTCOME",
    ]
    assert intent is not None
    assert intent.correlation_id == "trace-1"
    assert intent.prediction_ref == chain[0]["ref_id"]
    assert chain[2]["ref_id"] == intent.intent_id
    assert chain[3]["ref_id"] == "order-1"


def test_ledger_failure_does_not_break_decision_projection():
    class BrokenLedger:
        def append(self, **kwargs):
            raise OSError("disk unavailable")

    intent = _record_analysis_decisions(
        BrokenLedger(),
        correlation_id="trace-1",
        forecast=_forecast(),
        intent=_intent(),
    )

    assert intent is not None
    assert intent.correlation_id == "trace-1"
