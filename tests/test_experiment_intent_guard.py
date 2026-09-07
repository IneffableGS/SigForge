"""Commit C: EXPERIMENTAL intent production + admission store + guard tests."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.guard import guard_experimental_intent
from sigforge.experiments.intent import build_experimental_trade_intent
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
        symbol="BTCUSDT",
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


def _intent(definition: ExperimentalStrategyDefinition) -> TradeIntent:
    intent = build_experimental_trade_intent(
        decision=_decision(definition),
        definition=definition,
    )
    assert intent is not None
    return intent


def _admission(definition: ExperimentalStrategyDefinition) -> dict:
    return {
        "experiment_id": definition.experiment_id,
        "strategy_fingerprint": definition.fingerprint(),
        "status": "APPROVED",
        "approver": "human-1",
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def test_experimental_intent_source_additive() -> None:
    assert IntentSource.EXPERIMENTAL == "EXPERIMENTAL"
    assert IntentSource.HUMAN == "HUMAN"
    assert IntentSource.RESEARCH_ADVISORY == "RESEARCH_ADVISORY"
    assert IntentSource.SIGNAL == "SIGNAL"


def test_build_long_intent_has_experimental_provenance() -> None:
    definition = _definition()
    intent = _intent(definition)
    assert intent.intent_source is IntentSource.EXPERIMENTAL
    assert intent.intent_type == IntentType.OPEN_LONG
    source = intent.strategy_source
    assert source["experiment_id"] == "exp-0"
    assert source["strategy_fingerprint"] == definition.fingerprint()
    assert source["decision_fingerprint"] == "1" * 64
    assert source["signal_identity"] == "sig-1"
    assert source["max_holding_seconds"] == 1800
    assert intent.leverage == 5


def test_store_definition_and_admission(tmp_path) -> None:
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    definition = _definition()
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    state = store.state_for(definition.experiment_id)
    assert state["definition"]["experiment_id"] == "exp-0"
    assert state["admission"]["status"] == "APPROVED"
    assert state["admission"]["approver"] == "human-1"


def test_store_refuses_duplicate_definition(tmp_path) -> None:
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    store.add_definition(_definition())
    with pytest.raises(FileExistsError):
        store.add_definition(_definition())


def test_store_signal_consumption_is_monotonic(tmp_path) -> None:
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    definition = _definition()
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    assert store.is_signal_consumed("exp-0", "sig-1") is False
    store.consume_signal("exp-0", "sig-1")
    assert store.is_signal_consumed("exp-0", "sig-1") is True


def test_store_status_lifecycle(tmp_path) -> None:
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    definition = _definition()
    store.add_definition(definition)
    store.set_status("exp-0", "SIGNAL_DETECTED")
    store.set_status("exp-0", "EXPERIMENT_COMPLETED")
    assert store.state_for("exp-0")["status"] == "EXPERIMENT_COMPLETED"


def test_guard_passes_valid_intent() -> None:
    definition = _definition()
    reasons = guard_experimental_intent(
        _intent(definition),
        _admission(definition),
    )
    assert reasons == []


def test_guard_rejects_wrong_source() -> None:
    definition = _definition()
    intent = _intent(definition).model_copy(
        update={"intent_source": IntentSource.HUMAN}
    )
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("intent_source" in r for r in reasons)


def test_guard_rejects_missing_admission() -> None:
    reasons = guard_experimental_intent(_intent(_definition()), None)
    assert any("admission" in r for r in reasons)


def test_guard_rejects_consumed_signal() -> None:
    definition = _definition()
    reasons = guard_experimental_intent(
        _intent(definition),
        _admission(definition),
        signal_consumed=True,
    )
    assert any("consumed" in r for r in reasons)


def test_guard_rejects_completed_experiment() -> None:
    definition = _definition()
    reasons = guard_experimental_intent(
        _intent(definition),
        _admission(definition),
        completed=True,
    )
    assert any("completed" in r for r in reasons)


def test_guard_rejects_expired_experiment() -> None:
    definition = _definition()
    reasons = guard_experimental_intent(
        _intent(definition),
        _admission(definition),
        expired=True,
    )
    assert any("expired" in r for r in reasons)


def test_guard_rejects_cap_violation() -> None:
    definition = _definition()
    intent = _intent(definition).model_copy(
        update={
            "leverage": 10,
            "entry": _intent(definition).entry.model_copy(
                update={"notional_usdt": Decimal("200")}
            ),
        }
    )
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("notional" in r or "leverage" in r for r in reasons)
