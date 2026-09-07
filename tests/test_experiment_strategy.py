"""Commit B: frozen MA5/MA20 event-cross ExperimentalStrategy tests."""

from __future__ import annotations

from decimal import Decimal

from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.data_adapter import build_snapshot_from_raw
from sigforge.experiments.strategy import evaluate_experiment_strategy


def _definition(**overrides) -> ExperimentalStrategyDefinition:
    base = {
        "experiment_id": "exp-0",
        "strategy_id": "ma-cross-5-20",
        "strategy_version": "v1",
    }
    base.update(overrides)
    return ExperimentalStrategyDefinition(**base)


def _snapshot(closes: list[float]) -> object:
    bars = []
    first = 1_700_000_000_000
    for i, close in enumerate(closes):
        bars.append(
            {
                "timestamp": first + i * 300_000,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=first + len(bars) * 300_000 + 1000,
    )


GOLDEN_CLOSES = [100.0] * 16 + [90.0, 88.0, 86.0, 84.0, 200.0]
DEATH_CLOSES = [100.0] * 16 + [110.0, 112.0, 114.0, 116.0, 20.0]
FLAT_CLOSES = [100.0] * 21
EQUALITY_CROSS = [100.0] * 20 + [150.0]


def test_golden_cross_produces_long_decision() -> None:
    snap = _snapshot(GOLDEN_CLOSES)
    evaluation = evaluate_experiment_strategy(_definition(), snap)
    assert evaluation.action == "LONG"
    assert evaluation.decision is not None
    decision = evaluation.decision
    assert decision.action == "LONG"
    assert decision.signal_candle_close_time == snap.latest_closed_close_time
    assert decision.ma_fast_period == 5
    assert decision.ma_slow_period == 20
    assert decision.previous_ma_fast <= decision.previous_ma_slow
    assert decision.current_ma_fast > decision.current_ma_slow
    assert decision.strategy_fingerprint == _definition().fingerprint()
    assert decision.market_data_fingerprint == snap.fingerprint


def test_death_cross_produces_short_decision() -> None:
    snap = _snapshot(DEATH_CLOSES)
    evaluation = evaluate_experiment_strategy(_definition(), snap)
    assert evaluation.action == "SHORT"
    assert evaluation.decision is not None
    assert evaluation.decision.current_ma_fast < evaluation.decision.current_ma_slow


def test_no_cross_is_hold_without_decision() -> None:
    evaluation = evaluate_experiment_strategy(_definition(), _snapshot(FLAT_CLOSES))
    assert evaluation.action == "HOLD"
    assert evaluation.decision is None


def test_previous_equality_counts_as_cross_trigger() -> None:
    evaluation = evaluate_experiment_strategy(_definition(), _snapshot(EQUALITY_CROSS))
    assert evaluation.action == "LONG"
    assert evaluation.decision is not None
    assert evaluation.decision.previous_ma_fast == evaluation.decision.previous_ma_slow


def test_data_failure_is_no_decision_not_hold() -> None:
    snapshot = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=[],
        observed_at_ms=1,
    )
    evaluation = evaluate_experiment_strategy(_definition(), snapshot)
    assert evaluation.action == "NO_DECISION"
    assert evaluation.decision is None
    assert "DATA_UNAVAILABLE" in evaluation.reason


def test_repeated_evaluation_is_deterministic() -> None:
    snap = _snapshot(GOLDEN_CLOSES)
    definition = _definition()
    one = evaluate_experiment_strategy(definition, snap)
    two = evaluate_experiment_strategy(definition, snap)
    assert one.decision is not None and two.decision is not None
    assert one.decision.decision_fingerprint == two.decision.decision_fingerprint
    assert one.decision.signal_identity == two.decision.signal_identity


def test_different_inputs_produce_different_fingerprints() -> None:
    definition = _definition()
    golden = evaluate_experiment_strategy(definition, _snapshot(GOLDEN_CLOSES))
    other = list(GOLDEN_CLOSES)
    other[-1] += 1.0
    changed = evaluate_experiment_strategy(definition, _snapshot(other))
    assert golden.decision is not None and changed.decision is not None
    assert (
        golden.decision.decision_fingerprint
        != changed.decision.decision_fingerprint
    )


def test_definition_fingerprint_is_deterministic_and_frozen() -> None:
    definition = _definition()
    assert definition.fingerprint() == _definition().fingerprint()
    other = _definition(strategy_version="v2")
    assert definition.fingerprint() != other.fingerprint()


def test_decision_type_is_experimental_shape() -> None:
    snap = _snapshot(GOLDEN_CLOSES)
    decision = evaluate_experiment_strategy(_definition(), snap).decision
    assert isinstance(decision, ExperimentalStrategyDecision)
    assert decision.experiment_id == "exp-0"
    assert decision.timeframe == "5m"
    assert decision.symbol == "BTCUSDT"


def test_definition_caps_are_defaults() -> None:
    definition = _definition()
    assert definition.leverage == 5
    assert definition.margin_cap_usdt == Decimal("10")
    assert definition.notional_cap_usdt == Decimal("50")
    assert definition.tp_pct == Decimal("0.01")
    assert definition.sl_pct == Decimal("0.005")
    assert definition.max_holding_seconds == 1800
