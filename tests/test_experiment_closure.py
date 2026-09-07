"""Commit E: experimental evaluation-kind + closure state transitions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.lifecycle import (
    EVALUATION_LEDGER,
    EXPERIMENT_COMPLETED,
    OUTCOME,
    RECONCILIATION,
    RECONCILIATION_FAILURE,
    ExperimentLifecycle,
)
from sigforge.experiments.store import ExperimentalStore
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="exp-intent",
        symbol="SOLUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.EXPERIMENTAL,
        confidence=0.6,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            notional_usdt=Decimal("50"),
            risk_budget_pct=Decimal("0.001"),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.005"),
            take_profit_pct=Decimal("0.01"),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=30),
        agent_votes={},
        dissent=[],
        thesis_summary="experiment 0",
        leverage=5,
        strategy_source={
            "experiment_id": "exp-0",
            "max_holding_seconds": 1800,
        },
    )


def _order() -> OrderResult:
    return OrderResult(
        success=True,
        order_id="exit-1",
        fill_price=Decimal("101"),
        amount=Decimal("0.5"),
        message="filled",
    )


def _app(tmp_path) -> SimpleNamespace:
    return SimpleNamespace(
        decision_ledger=DecisionLedger(tmp_path / "decision.db"),
        data_dir=tmp_path,
    )


def test_default_closure_kind_unchanged(tmp_path) -> None:
    app = _app(tmp_path)
    record_post_trade_closure(
        app,
        correlation_id="trace-1",
        intent=_intent(),
        order=_order(),
    )
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    kinds = [row["kind"] for row in evaluation.by_kind("strategy_outcome")]
    assert kinds == ["strategy_outcome"]


def test_experimental_evaluation_kind(tmp_path) -> None:
    app = _app(tmp_path)
    record_post_trade_closure(
        app,
        correlation_id="trace-exp",
        intent=_intent(),
        order=_order(),
        evaluation_kind="experimental_strategy_outcome",
    )
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    rows = evaluation.by_kind("experimental_strategy_outcome")
    assert len(rows) == 1
    assert rows[0]["payload"]["reconciliation_status"] == "PASS"
    assert rows[0]["payload"]["experiment_id"] == "exp-0"
    assert app.decision_ledger.has_stage("trace-exp", "RECONCILIATION") is True


def _lifecycle(tmp_path) -> ExperimentLifecycle:
    definition = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )
    store = ExperimentalStore(tmp_path / "exp.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    lifecycle = ExperimentLifecycle(store, definition)
    store.set_status("exp-0", "EXITED")
    return lifecycle


def test_closure_state_transitions_pass(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    assert lifecycle.record_reconciliation("PASS") is True
    assert lifecycle.status == RECONCILIATION
    assert lifecycle.record_outcome() is True
    assert lifecycle.status == OUTCOME
    assert lifecycle.record_evaluation() is True
    assert lifecycle.status == EVALUATION_LEDGER
    assert lifecycle.complete() is True
    assert lifecycle.status == EXPERIMENT_COMPLETED


def test_reconciliation_failure_is_terminal_failure_state(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    assert lifecycle.record_reconciliation("FAIL") is True
    assert lifecycle.status == RECONCILIATION_FAILURE
    assert lifecycle.record_outcome() is False
