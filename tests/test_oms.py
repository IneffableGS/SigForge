from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits


def _limits(**o):
    base = dict(
        max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03,
        max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005,
        max_leverage=3, liquidation_buffer_pct=0.2,
    )
    base.update(o)
    return RiskLimits(**base)


def _intent(**o):
    base = dict(
        intent_id="i1", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, confidence=0.7,
        entry=EntrySpec(type="market", price=None, size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={}, dissent=[], thesis_summary="t",
    )
    base.update(o)
    return TradeIntent(**base)


def _ctx():
    return RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))


def _oms():
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    return OrderManagementSystem(ex, RiskEngine(_limits())), ex


def test_market_open_long_executes_with_protection():
    oms, ex = _oms()
    result = oms.execute_intent(_intent(), _ctx())
    assert result.success is True
    assert result.fill_price == Decimal("100.00")
    assert result.stop_loss_order_id is not None
    assert result.take_profit_order_id is not None
    assert result.stop_loss_price == Decimal("98.00")
    assert result.take_profit_price == Decimal("106.00")


def test_leverage_is_set_and_sized():
    oms, ex = _oms()
    result = oms.execute_intent(_intent(leverage=3), _ctx())
    assert ("BTC/USDT", 3) in ex.leverage_calls
    assert result.amount == Decimal("0.45000")
    assert result.leverage == 3
    assert result.liquidation_price == Decimal("66.67")


def test_spot_has_no_liquidation_price():
    oms, ex = _oms()
    result = oms.execute_intent(_intent(), _ctx())
    assert result.liquidation_price is None


def test_risk_rejection_returns_failure_using_reasons():
    oms, ex = _oms()
    ctx = RiskContext(
        equity_usdt=Decimal("300"), current_price=Decimal("100"), daily_pnl_pct=Decimal("-0.05")
    )
    result = oms.execute_intent(_intent(), ctx)
    assert result.success is False
    assert "日亏损" in result.message
