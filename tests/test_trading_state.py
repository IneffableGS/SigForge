"""M3 S4 — TradingState machinery (trading_state_v0 retired in C1-FZ-003)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.adapters.risk_to_verdict import to_risk_verdict
from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import ExecutionSettings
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


def _close_intent(**overrides) -> TradeIntent:
    return _intent(
        intent_type=IntentType.CLOSE,
        entry=None,
        **overrides,
    )


def _ctx(**overrides) -> RiskContext:
    base = dict(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    base.update(overrides)
    return RiskContext(**base)


def test_trading_state_v0_retired():
    assert not hasattr(ExecutionSettings(), "trading_state_v0")


def test_trading_state_enum_exported():
    from sigforge.contracts import TradingState as Exported

    assert Exported.NORMAL == "normal"
    assert Exported.REDUCING == "reducing"
    assert Exported.HALTED == "halted"


def test_normal_open_can_pass_other_rules():
    engine = RiskEngine(_limits(), use_trading_state=True)
    result = engine.pre_check(
        _intent(),
        _ctx(trading_state=TradingState.NORMAL),
    )
    assert result.passed is True


def test_reducing_rejects_open_allows_close():
    engine = RiskEngine(_limits(), use_trading_state=True)
    open_result = engine.pre_check(
        _intent(),
        _ctx(trading_state=TradingState.REDUCING, open_position_count=1),
    )
    assert open_result.passed is False
    verdict = to_risk_verdict(open_result)
    assert "TRADING_STATE_REDUCING" in verdict.reason_codes or any(
        "REDUCING" in r for r in open_result.reasons
    )

    close_result = engine.pre_check(
        _close_intent(),
        _ctx(trading_state=TradingState.REDUCING, open_position_count=1),
    )
    assert close_result.passed is True


def test_halted_rejects_open():
    engine = RiskEngine(_limits(), use_trading_state=True)
    result = engine.pre_check(
        _intent(),
        _ctx(trading_state=TradingState.HALTED),
    )
    assert result.passed is False
    verdict = to_risk_verdict(result)
    assert (
        "TRADING_HALTED" in verdict.reason_codes
        or "TRADING_STATE_HALTED" in verdict.reason_codes
        or any("HALTED" in r or "暂停" in r for r in result.reasons)
    )


def test_halted_via_trading_halted_bool_when_flag_on():
    engine = RiskEngine(_limits(), use_trading_state=True)
    result = engine.pre_check(
        _intent(),
        _ctx(trading_halted=True, trading_state=None),
    )
    assert result.passed is False


def test_flag_off_reducing_enum_ignored():
    """Flag false: REDUCING enum alone must not change legacy path."""
    engine = RiskEngine(_limits(), use_trading_state=False)
    result = engine.pre_check(
        _intent(),
        _ctx(trading_state=TradingState.REDUCING),
    )
    assert result.passed is True
