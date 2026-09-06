"""M3+M4: post-fill RECONCILIATION and strategy_outcome ledger closure."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import sigforge.application.trade_service as trade_service
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="strategy-intent-1",
        symbol="BTCUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.HUMAN,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="synthetic strategy fill",
        strategy_source={
            "candidate_id": "cand-1",
            "evidence_id": "ev-1",
        },
    )


def _order() -> OrderResult:
    return OrderResult(
        success=True,
        order_id="venue-order-1",
        client_order_id="client-order-1",
        internal_order_id="oms-order-1",
        exchange_order_id="exchange-order-1",
        message="filled",
        fill_price=Decimal("100.0"),
        amount=Decimal("0.05"),
    )


def _app(tmp_path) -> SimpleNamespace:
    return SimpleNamespace(
        decision_ledger=DecisionLedger(tmp_path / "decision.db"),
        data_dir=tmp_path,
    )


def test_reconciliation_stage_recorded_after_successful_fill(tmp_path) -> None:
    app = _app(tmp_path)
    result = record_post_trade_closure(
        app,
        correlation_id="trace-1",
        intent=_intent(),
        order=_order(),
    )
    assert result["status"] == "RECORDED"
    assert result["reconciliation"] == "PASS"
    assert result["decision_ledger"] is True
    assert result["evaluation_ledger"] is True
    assert app.decision_ledger.has_stage("trace-1", "RECONCILIATION") is True
    rows = [
        row
        for row in app.decision_ledger.get_chain("trace-1")
        if row["stage"] == "RECONCILIATION"
    ]
    assert len(rows) == 1
    assert rows[0]["ref_id"] == "venue-order-1"
    payload = rows[0]["payload"]
    assert payload["trace_id"] == "trace-1"
    assert payload["intent_id"] == "strategy-intent-1"
    assert payload["candidate_id"] == "cand-1"
    assert payload["strategy_id"] == "cand-1"
    assert payload["order_id"] == "venue-order-1"
    assert payload["exchange_order_id"] == "exchange-order-1"
    assert payload["fill_id"] == "oms-order-1"
    assert payload["reconciliation_status"] == "PASS"

    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    entries = evaluation.by_trace("trace-1")
    assert len(entries) == 1
    assert entries[0]["kind"] == "strategy_outcome"
    epayload = entries[0]["payload"]
    assert epayload["realized_pnl"] is None
    assert epayload["intent_id"] == "strategy-intent-1"
    assert epayload["candidate_id"] == "cand-1"
    assert epayload["order_id"] == "venue-order-1"
    assert epayload["reconciliation_status"] == "PASS"
    timestamp = datetime.fromisoformat(epayload["evaluation_timestamp"])
    assert timestamp.tzinfo is not None


def test_unsuccessful_order_is_skipped(tmp_path) -> None:
    app = _app(tmp_path)
    failed = OrderResult(success=False, message="rejected")
    result = record_post_trade_closure(
        app,
        correlation_id="trace-2",
        intent=_intent(),
        order=failed,
    )
    assert result["status"] == "SKIPPED"
    assert app.decision_ledger.has_stage("trace-2", "RECONCILIATION") is False
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    assert evaluation.by_trace("trace-2") == []


def test_missing_intent_is_skipped(tmp_path) -> None:
    app = _app(tmp_path)
    result = record_post_trade_closure(
        app,
        correlation_id="trace-3",
        intent=None,
        order=_order(),
    )
    assert result["status"] == "SKIPPED"
    assert app.decision_ledger.has_stage("trace-3", "RECONCILIATION") is False
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    assert evaluation.by_trace("trace-3") == []


def test_missing_decision_ledger_is_partial(tmp_path) -> None:
    app = SimpleNamespace(data_dir=tmp_path)
    result = record_post_trade_closure(
        app,
        correlation_id="trace-4",
        intent=_intent(),
        order=_order(),
    )
    assert result["status"] == "RECORDED_PARTIAL"
    assert result["decision_ledger"] is False
    assert result["evaluation_ledger"] is True
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    entries = evaluation.by_trace("trace-4")
    assert len(entries) == 1
    assert entries[0]["kind"] == "strategy_outcome"


class _RaisingDecisionLedger:
    def append(self, **kwargs) -> int:
        raise RuntimeError("simulated decision ledger failure")


def test_decision_ledger_failure_is_non_blocking(tmp_path) -> None:
    app = SimpleNamespace(
        decision_ledger=_RaisingDecisionLedger(),
        data_dir=tmp_path,
    )
    result = record_post_trade_closure(
        app,
        correlation_id="trace-5",
        intent=_intent(),
        order=_order(),
    )
    assert result["status"] == "RECORDED_PARTIAL"
    assert result["decision_ledger"] is False
    assert result["evaluation_ledger"] is True
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    assert len(evaluation.by_trace("trace-5")) == 1


def test_evaluation_ledger_failure_is_non_blocking(tmp_path) -> None:
    blocked = tmp_path / "blocked_eval_dir"
    blocked.write_text("not a directory", encoding="utf-8")
    app = SimpleNamespace(
        decision_ledger=DecisionLedger(tmp_path / "decision.db"),
        data_dir=blocked,
    )
    result = record_post_trade_closure(
        app,
        correlation_id="trace-6",
        intent=_intent(),
        order=_order(),
    )
    assert result["status"] == "RECORDED_PARTIAL"
    assert result["decision_ledger"] is True
    assert result["evaluation_ledger"] is False
    assert app.decision_ledger.has_stage("trace-6", "RECONCILIATION") is True


def test_trade_service_success_path_wires_post_trade_closure() -> None:
    """Guard: the strategy fill success path must invoke post-trade closure."""
    source = Path(trade_service.__file__).read_text(encoding="utf-8")
    assert (
        "from sigforge.application.post_trade_closure import "
        "record_post_trade_closure" in source
    )
    assert "record_post_trade_closure(" in source
    assert source.index("record_post_trade_closure(") > source.index(
        "ensure_outcome_published("
    )
