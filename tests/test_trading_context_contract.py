from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState


def _context(**overrides):
    base = dict(
        mode=TradingMode.PAPER,
        venue="fake",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="paper_default",
        approval_policy="paper_auto",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=False,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def test_trading_context_accepts_valid_enums():
    ctx = _context()
    assert ctx.mode == TradingMode.PAPER
    assert ctx.venue == "fake"
    assert ctx.execution_backend == ExecutionBackend.NATIVE
    assert ctx.trading_state == TradingState.NORMAL
    assert ctx.kill_switch is False


def test_trading_context_rejects_invalid_mode():
    with pytest.raises(ValidationError):
        _context(mode="production")


def test_trading_context_requires_venue():
    with pytest.raises(ValidationError):
        _context(venue="")


def test_trading_context_kill_switch_and_halted_state():
    kill = _context(kill_switch=True)
    assert kill.kill_switch is True

    halted = _context(trading_state=TradingState.HALTED)
    assert halted.trading_state == TradingState.HALTED

    reducing = _context(trading_state=TradingState.REDUCING)
    assert reducing.trading_state == TradingState.REDUCING


def test_trading_context_testnet_and_live_modes():
    testnet = _context(mode=TradingMode.TESTNET, venue="binance_testnet", allow_real_order=True)
    assert testnet.mode == TradingMode.TESTNET
    assert testnet.venue == "binance_testnet"

    live = _context(mode=TradingMode.LIVE, venue="binance_live", allow_real_order=True)
    assert live.mode == TradingMode.LIVE


def test_trading_context_rejects_invalid_trading_state():
    with pytest.raises(ValidationError):
        _context(trading_state="paused")
