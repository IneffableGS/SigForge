from __future__ import annotations

from sigforge.application.strategy_engine.position_lifecycle import (
    EXIT_PRIORITY,
    ExitReason,
    PositionManager,
    PositionState,
    select_exit_reason,
)


def test_valid_lifecycle_transitions() -> None:
    pm = PositionManager()
    pm.create("p1", "BTC/USDT", "long")
    assert pm.transition("p1", PositionState.ENTRY_PENDING) == (True, "")
    assert pm.transition("p1", PositionState.OPEN) == (True, "")
    assert pm.transition("p1", PositionState.EXIT_PENDING) == (True, "")
    assert pm.transition("p1", PositionState.CLOSED) == (True, "")


def test_invalid_transition_rejected() -> None:
    pm = PositionManager()
    pm.create("p1", "BTC/USDT", "long")
    ok, reason = pm.transition("p1", PositionState.OPEN)  # skip ENTRY_PENDING
    assert ok is False
    assert "INVALID_TRANSITION" in reason


def test_closed_is_terminal_no_duplicate() -> None:
    pm = PositionManager()
    pm.create("p1", "BTC/USDT", "long")
    pm.transition("p1", PositionState.ENTRY_PENDING)
    pm.transition("p1", PositionState.OPEN)
    pm.transition("p1", PositionState.CLOSED)
    ok, reason = pm.transition("p1", PositionState.OPEN)
    assert ok is False
    assert "INVALID_TRANSITION" in reason


def test_unknown_position_rejected() -> None:
    pm = PositionManager()
    ok, reason = pm.transition("missing", PositionState.OPEN)
    assert ok is False
    assert reason == "UNKNOWN_POSITION"


def test_exit_priority_emergency_highest() -> None:
    reason = select_exit_reason({ExitReason.STOP_LOSS, ExitReason.EMERGENCY_FLATTEN, ExitReason.TAKE_PROFIT})
    assert reason == ExitReason.EMERGENCY_FLATTEN


def test_exit_priority_risk_over_stop_over_take() -> None:
    assert select_exit_reason({ExitReason.TAKE_PROFIT, ExitReason.STOP_LOSS}) == ExitReason.STOP_LOSS
    assert select_exit_reason({ExitReason.STOP_LOSS, ExitReason.RISK_EXIT}) == ExitReason.RISK_EXIT


def test_exit_priority_reversal_over_time() -> None:
    assert select_exit_reason({ExitReason.TIME_STOP, ExitReason.SIGNAL_REVERSAL}) == ExitReason.SIGNAL_REVERSAL


def test_no_trigger_returns_none() -> None:
    assert select_exit_reason(set()) is None


def test_exit_priority_monotonic() -> None:
    # priority values must be unique and ascending authority order
    values = list(EXIT_PRIORITY.values())
    assert len(values) == len(set(values))
    assert EXIT_PRIORITY[ExitReason.EMERGENCY_FLATTEN] == 0
