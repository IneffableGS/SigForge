"""Task C1: P0 Emergency Gate tests."""

from __future__ import annotations

import pytest
from sigforge.application.emergency_gate import (
    EmergencyState,
    activate_emergency,
    clear_emergency,
    is_emergency_active,
)
from sigforge.contracts.trading_context import (
    CapitalLimit,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from decimal import Decimal


def _ctx(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        risk_profile="testnet",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("200")),
        allow_real_order=True,
    )
    base.update(overrides)
    return TradingContext(**base)


# --- activate ---

def test_activate_sets_kill_switch():
    ctx = _ctx()
    activate_emergency(ctx, reason="unexpected fill")
    assert ctx.kill_switch is True


def test_activate_sets_halted():
    ctx = _ctx()
    activate_emergency(ctx, reason="position mismatch")
    assert ctx.trading_state == TradingState.HALTED


def test_activate_sets_promotion_locked():
    ctx = _ctx()
    activate_emergency(ctx, reason="ledger corruption")
    assert ctx.promotion_locked is True


def test_activate_returns_state_active():
    ctx = _ctx()
    state = activate_emergency(ctx, reason="test")
    assert isinstance(state, EmergencyState)
    assert state.active is True
    assert state.promotion_locked is True
    assert "test" in state.reason


def test_is_emergency_active_true_after_activate():
    ctx = _ctx()
    activate_emergency(ctx, reason="x")
    assert is_emergency_active(ctx) is True


def test_is_emergency_active_false_before_activate():
    ctx = _ctx()
    assert is_emergency_active(ctx) is False


# --- clear (manual only) ---

def test_clear_removes_kill_switch():
    ctx = _ctx()
    activate_emergency(ctx, reason="x")
    clear_emergency(ctx)
    assert ctx.kill_switch is False


def test_clear_restores_normal_state():
    ctx = _ctx()
    activate_emergency(ctx, reason="x")
    clear_emergency(ctx)
    assert ctx.trading_state == TradingState.NORMAL


def test_clear_returns_inactive_state():
    ctx = _ctx()
    activate_emergency(ctx, reason="x")
    state = clear_emergency(ctx)
    assert state.active is False


def test_clear_does_not_auto_unlock_promotion():
    """promotion_locked stays True after clear — operator must confirm via runbook."""
    ctx = _ctx()
    activate_emergency(ctx, reason="x")
    state = clear_emergency(ctx)
    # promotion_locked remains True on the context (runbook step required)
    assert ctx.promotion_locked is True


def test_clear_without_activate_is_safe():
    """Calling clear on a non-emergency context must not crash."""
    ctx = _ctx()
    state = clear_emergency(ctx)
    assert state.active is False


# --- TradingContext new fields ---

def test_trading_context_has_promotion_locked():
    ctx = _ctx()
    assert hasattr(ctx, "promotion_locked")
    assert ctx.promotion_locked is False


def test_trading_context_has_emergency_reason():
    ctx = _ctx()
    assert hasattr(ctx, "emergency_reason")
    assert ctx.emergency_reason is None


# --- flag default OFF ---

def test_emergency_gate_flag_default_off():
    from sigforge.core.config.settings import ExecutionSettings
    s = ExecutionSettings()
    assert s.emergency_gate_v0 is False


def test_ops_gate_phases_flag_default_off():
    from sigforge.core.config.settings import ExecutionSettings
    s = ExecutionSettings()
    assert s.ops_gate_phases_v0 is False


def test_capital_thin_limits_flag_default_off():
    from sigforge.core.config.settings import ExecutionSettings
    s = ExecutionSettings()
    assert s.capital_thin_limits_v0 is False
