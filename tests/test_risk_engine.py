from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits


def _limits(**overrides) -> RiskLimits:
    base = dict(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    base.update(overrides)
    return RiskLimits(**base)


def _intent(**overrides) -> TradeIntent:
    base = dict(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )
    base.update(overrides)
    return TradeIntent(**base)


def _ctx(**overrides) -> RiskContext:
    base = dict(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    base.update(overrides)
    return RiskContext(**base)


def test_clean_intent_passes_pre_check():
    engine = RiskEngine(_limits())
    result = engine.pre_check(_intent(), _ctx())
    assert result.passed is True


def test_halted_trading_rejected():
    engine = RiskEngine(_limits())
    result = engine.pre_check(_intent(), _ctx(trading_halted=True))
    assert result.passed is False
    assert any("熔断" in r for r in result.reasons)


def test_position_size_over_limit_rejected():
    engine = RiskEngine(_limits(max_position_pct=0.03))
    intent = _intent(
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05"))
    )
    result = engine.pre_check(intent, _ctx())
    assert result.passed is False
    assert any("仓位" in r for r in result.reasons)


def test_daily_loss_blocks_new_open():
    engine = RiskEngine(_limits())
    result = engine.pre_check(_intent(), _ctx(daily_pnl_pct=Decimal("-0.05")))
    assert result.passed is False
    assert any("日亏损" in r for r in result.reasons)


def test_max_open_positions_blocks_new_open():
    engine = RiskEngine(_limits())
    result = engine.pre_check(_intent(), _ctx(open_position_count=3))
    assert result.passed is False
    assert any("持仓数" in r for r in result.reasons)


def test_pending_symbol_rejected():
    engine = RiskEngine(_limits())
    result = engine.pre_check(_intent(), _ctx(pending_approval_symbols={"BTC/USDT"}))
    assert result.passed is False
    assert any("待确认" in r for r in result.reasons)


def test_expired_intent_rejected():
    engine = RiskEngine(_limits())
    intent = _intent(valid_until=datetime.now(timezone.utc) - timedelta(seconds=1))
    result = engine.pre_check(intent, _ctx())
    assert result.passed is False
    assert any("过期" in r for r in result.reasons)


def test_leverage_over_max_rejected():
    engine = RiskEngine(_limits(max_leverage=3))
    result = engine.pre_check(_intent(leverage=5), _ctx())
    assert result.passed is False
    assert any("杠杆" in r for r in result.reasons)


def test_stop_loss_beyond_liquidation_buffer_rejected():
    # leverage=10 -> approx liquidation move = 1/10 = 0.10; buffer 0.2 -> max sl = 0.08.
    # stop_loss_pct=0.10 is within the ExitSpec contract cap (<=0.10) but exceeds the
    # liquidation-safe boundary, so the engine must reject it.
    engine = RiskEngine(_limits(max_leverage=10, liquidation_buffer_pct=0.2))
    intent = _intent(
        leverage=10,
        exit=ExitSpec(stop_loss_pct=Decimal("0.10"), take_profit_pct=Decimal("0.06")),
    )
    result = engine.pre_check(intent, _ctx())
    assert result.passed is False
    assert any("强平" in r for r in result.reasons)


def test_safe_leverage_stop_loss_passes():
    # 5% size x 2x leverage = 10% effective exposure; allow it under the
    # position cap so this test exercises the safe-leverage/stop-loss path.
    engine = RiskEngine(
        _limits(max_leverage=5, liquidation_buffer_pct=0.2, max_position_pct=0.10)
    )
    intent = _intent(
        leverage=2,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
    )
    result = engine.pre_check(intent, _ctx())
    assert result.passed is True


def test_post_check_uses_reasons_attribute_not_typo():
    # Regression guard for the legacy `post.reasones` bug.
    engine = RiskEngine(_limits())
    result = engine.post_check(_intent(), _ctx())
    assert hasattr(result, "reasons")
    assert result.phase == "post"
    assert result.passed is True


def test_post_check_price_drift_rejected():
    engine = RiskEngine(_limits(price_drift_pct=0.005))
    intent = _intent(
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05"))
    )
    result = engine.post_check(intent, _ctx(), confirm_price=Decimal("101"))
    assert result.passed is False
    assert any("漂移" in r for r in result.reasons)
