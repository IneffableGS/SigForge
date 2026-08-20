from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import CapitalThinLimitsSettings
from sigforge.layer5_execution.risk.capital_guard import check_thin_capital_limits


def _intent(size_pct: str, leverage: int) -> TradeIntent:
    return TradeIntent(
        intent_id="t-leverage",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal(size_pct)),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="leverage limit test",
        leverage=leverage,
    )


def _limits() -> CapitalThinLimitsSettings:
    return CapitalThinLimitsSettings(
        live_capital_max_usdt=200.0,
        max_position_notional_usdt=100.0,
        max_open_orders=3,
        max_total_exposure_usdt=200.0,
        max_daily_loss_percent=0.1,
    )


def test_thin_capital_notional_accounts_for_leverage() -> None:
    """Leverage must multiply the proposed notional, never bypass the cap."""
    intent = _intent("0.10", leverage=10)
    result = check_thin_capital_limits(
        intent,
        equity_usdt=Decimal("120"),
        open_position_count=0,
        daily_pnl_pct=Decimal("0"),
        total_open_notional_usdt=Decimal("0"),
        limits=_limits(),
    )
    # 120 * 0.10 * 10 = 120 USDT > 100 max_position_notional
    assert result.passed is False
    assert any("max_position_notional" in r for r in result.reasons)


def test_thin_capital_unleveraged_notional_passes() -> None:
    intent = _intent("0.08", leverage=1)
    result = check_thin_capital_limits(
        intent,
        equity_usdt=Decimal("120"),
        open_position_count=0,
        daily_pnl_pct=Decimal("0"),
        total_open_notional_usdt=Decimal("0"),
        limits=_limits(),
    )
    # 120 * 0.08 * 1 = 9.6 USDT <= 100
    assert result.passed is True
