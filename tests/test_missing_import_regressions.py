"""Regressions for names that were used but never imported (NameError at runtime)."""

from __future__ import annotations

from datetime import timezone
from decimal import Decimal


def test_balance_observation_default_observed_at_is_utc():
    from sigforge.contracts.balance import BalanceObservation

    obs = BalanceObservation(asset="USDT", free=Decimal("1"), total=Decimal("1"), source="exchange")

    assert obs.observed_at.tzinfo is timezone.utc


def test_pnl_record_default_computed_at_is_utc():
    from sigforge.contracts.pnl_record import PnLRecord

    record = PnLRecord(position_id="p-1", symbol="BTC/USDT", status="unknown")

    assert record.computed_at.tzinfo is timezone.utc


def test_factor_portfolio_backtest_command_resolves_backtester():
    from sigforge.cli import factor
    from sigforge.layer2_factor.portfolio_backtest import run_portfolio_backtest

    assert factor.run_portfolio_backtest is run_portfolio_backtest
