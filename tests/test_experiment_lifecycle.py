"""Commit D: one-shot Experiment lifecycle state machine tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.lifecycle import ExperimentLifecycle
from sigforge.experiments.store import ExperimentalStore


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _decision(definition: ExperimentalStrategyDefinition) -> ExperimentalStrategyDecision:
    return ExperimentalStrategyDecision(
        experiment_id=definition.experiment_id,
        strategy_id=definition.strategy_id,
        strategy_version=definition.strategy_version,
        strategy_fingerprint=definition.fingerprint(),
        market_data_fingerprint="0" * 64,
        symbol="SOLUSDT",
        timeframe="5m",
        signal_candle_open_time=1_700_000_000_000,
        signal_candle_close_time=1_700_000_300_000,
        action="LONG",
        ma_fast_period=5,
        ma_slow_period=20,
        previous_ma_fast=99.0,
        previous_ma_slow=100.0,
        current_ma_fast=101.0,
        current_ma_slow=100.5,
        reason="golden cross",
        signal_identity="sig-1",
        decision_fingerprint="1" * 64,
    )


def _fill() -> OrderResult:
    return OrderResult(
        success=True,
        order_id="ord-1",
        fill_price=Decimal("100"),
        amount=Decimal("0.5"),
        message="filled",
    )


def _lifecycle(tmp_path) -> ExperimentLifecycle:
    definition = _definition()
    store = ExperimentalStore(tmp_path / "exp.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    return ExperimentLifecycle(store, definition)


def test_signal_detected_after_first_decision(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    assert lifecycle.mark_signal(_decision(_definition())) == []
    assert lifecycle.status == "SIGNAL_DETECTED"


def test_duplicate_signal_is_rejected(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    decision = _decision(_definition())
    lifecycle.mark_signal(decision)
    assert lifecycle.mark_signal(decision) != []


def test_entry_pending_then_entered_only_on_fill(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    decision = _decision(_definition())
    lifecycle.mark_signal(decision)
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is not None
    assert reasons == []
    assert lifecycle.status == "ENTRY_PENDING"
    # Order submission alone must not mark ENTERED.
    assert lifecycle.on_entry_fill(OrderResult(success=False, message="rejected")) is False
    assert lifecycle.status == "ENTRY_PENDING"
    assert lifecycle.on_entry_fill(_fill()) is True
    assert lifecycle.status == "ENTERED"


def test_entered_to_exited_requires_real_exit_fill(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    decision = _decision(_definition())
    lifecycle.mark_signal(decision)
    intent, _ = lifecycle.prepare_intent(decision)
    assert intent is not None
    lifecycle.on_entry_fill(_fill())
    assert lifecycle.on_exit_request() is True
    assert lifecycle.status == "EXIT_PENDING"
    assert lifecycle.on_exit_fill(OrderResult(success=False, message="failed")) is False
    assert lifecycle.on_exit_fill(_fill()) is True
    assert lifecycle.status == "EXITED"


def test_one_shot_completed_experiment_rejects_new_entry(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    decision = _decision(_definition())
    lifecycle.mark_signal(decision)
    intent, _ = lifecycle.prepare_intent(decision)
    assert intent is not None
    lifecycle.on_entry_fill(_fill())
    lifecycle.on_exit_request()
    lifecycle.on_exit_fill(_fill())
    lifecycle.complete()
    assert lifecycle.status == "EXPERIMENT_COMPLETED"
    assert lifecycle.mark_signal(decision) != []


def test_cannot_enter_pending_without_signal(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    decision = _decision(_definition())
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is None
    assert reasons != []
