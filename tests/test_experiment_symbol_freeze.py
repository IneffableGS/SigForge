"""8.4A-17: Experiment 0 symbol freeze = SOLUSDT (BTCUSDT/others rejected)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.intent_source import IntentSource
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.guard import guard_experimental_intent
from sigforge.experiments.intent import build_experimental_trade_intent
from sigforge.experiments.store import ExperimentalStore


def _decision(definition: ExperimentalStrategyDefinition):
    from sigforge.experiments.contracts import ExperimentalStrategyDecision

    return ExperimentalStrategyDecision(
        experiment_id=definition.experiment_id,
        strategy_id=definition.strategy_id,
        strategy_version=definition.strategy_version,
        strategy_fingerprint=definition.fingerprint(),
        market_data_fingerprint="0" * 64,
        symbol=definition.symbol,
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


def _admission(definition: ExperimentalStrategyDefinition) -> dict:
    return {
        "experiment_id": definition.experiment_id,
        "strategy_fingerprint": definition.fingerprint(),
        "status": "APPROVED",
        "approver": "human-1",
    }


def test_default_symbol_is_solusdt() -> None:
    definition = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )
    assert definition.symbol == "SOLUSDT"


def test_symbol_is_part_of_definition_fingerprint() -> None:
    base = dict(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )
    sol = ExperimentalStrategyDefinition(**base).fingerprint()
    btc = ExperimentalStrategyDefinition(**base, symbol="BTCUSDT").fingerprint()
    assert sol != btc


def test_guard_allows_solusdt_intent() -> None:
    definition = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )
    intent = build_experimental_trade_intent(
        decision=_decision(definition),
        definition=definition,
    )
    assert intent is not None
    assert intent.symbol == "SOLUSDT"
    assert guard_experimental_intent(intent, _admission(definition)) == []


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT"])
def test_guard_rejects_non_solusdt_symbols(symbol: str) -> None:
    definition = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
        symbol=symbol,
    )
    intent = build_experimental_trade_intent(
        decision=_decision(definition),
        definition=definition,
    )
    assert intent is not None
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("symbol" in r for r in reasons)


def test_store_rejects_non_solusdt_definition(tmp_path) -> None:
    store = ExperimentalStore(tmp_path / "exp.jsonl")
    btc = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
        symbol="BTCUSDT",
    )
    with pytest.raises(ValueError):
        store.add_definition(btc)
