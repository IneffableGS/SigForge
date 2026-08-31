"""WP-05: RiskGuard kill_switch / trading_state hard rejects (qualification only)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.adapters.risk_to_verdict import to_risk_verdict
from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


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
        entry=EntrySpec(
            type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )
    base.update(overrides)
    return TradeIntent(**base)


def _close_intent(**overrides) -> TradeIntent:
    return _intent(intent_type=IntentType.CLOSE, entry=None, **overrides)


def _risk_ctx(**overrides) -> RiskContext:
    base = dict(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    base.update(overrides)
    return RiskContext(**base)


def _trading_context(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.PAPER,
        venue="fake",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="paper_default",
        approval_policy="paper_auto",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("50000")
        ),
        allow_real_order=False,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _guard(*, kill_switch_v0: bool = True, execution_quote_v0: bool = False) -> RiskGuard:
    engine = RiskEngine(_limits(), use_trading_state=True)
    return RiskGuard(
        engine,
        kill_switch_v0=kill_switch_v0,
        execution_quote_v0=execution_quote_v0,
    )


def test_mvp_risk_flags_default_off() -> None:
    settings = ExecutionSettings()
    assert settings.risk_guard_v0 is False
    assert settings.kill_switch_v0 is False
    assert settings.execution_quote_v0 is False


def test_risk_guard_has_no_sizing_api() -> None:
    guard = _guard()
    assert not hasattr(guard, "size")
    assert not hasattr(guard, "compute_order_amount")


def test_kill_switch_hard_rejects_open() -> None:
    guard = _guard(kill_switch_v0=True)
    result = guard.pre(
        _intent(),
        _risk_ctx(),
        trading_context=_trading_context(kill_switch=True),
    )
    assert result.passed is False
    verdict = to_risk_verdict(result)
    assert "KILL_SWITCH" in verdict.reason_codes or any(
        "KILL" in r.upper() or "kill" in r.lower() for r in result.reasons
    )


@pytest.mark.parametrize(
    "intent_type",
    [IntentType.OPEN_LONG, IntentType.OPEN_SHORT, IntentType.ADD, IntentType.REVERSE],
)
def test_halted_hard_rejects_opens(intent_type: IntentType) -> None:
    guard = _guard(kill_switch_v0=True)
    result = guard.pre(
        _intent(intent_type=intent_type),
        _risk_ctx(
            open_position_count=1
            if intent_type in {IntentType.ADD, IntentType.REVERSE}
            else 0
        ),
        trading_context=_trading_context(trading_state=TradingState.HALTED),
    )
    assert result.passed is False


def test_reducing_rejects_open_allows_close() -> None:
    guard = _guard(kill_switch_v0=True)
    open_result = guard.pre(
        _intent(),
        _risk_ctx(open_position_count=1),
        trading_context=_trading_context(trading_state=TradingState.REDUCING),
    )
    assert open_result.passed is False

    close_result = guard.pre(
        _close_intent(),
        _risk_ctx(open_position_count=1),
        trading_context=_trading_context(trading_state=TradingState.REDUCING),
    )
    assert close_result.passed is True


def test_circuit_breaker_halt_not_wiped_by_normal_trading_context() -> None:
    """TradingContext NORMAL must not clear RiskContext.trading_halted (circuit breaker)."""
    guard = _guard(kill_switch_v0=True)
    result = guard.pre(
        _intent(),
        _risk_ctx(trading_halted=True),
        trading_context=_trading_context(trading_state=TradingState.NORMAL),
    )
    assert result.passed is False
    assert any("HALTED" in r.upper() for r in result.reasons)


def test_kill_switch_allows_close() -> None:
    guard = _guard(kill_switch_v0=True)
    result = guard.pre(
        _close_intent(),
        _risk_ctx(open_position_count=1),
        trading_context=_trading_context(kill_switch=True),
    )
    assert result.passed is True


def test_kill_switch_flag_off_ignores_kill_context() -> None:
    """kill_switch_v0 OFF: TradingContext.kill_switch must not change legacy path."""
    guard = _guard(kill_switch_v0=False)
    result = guard.pre(
        _intent(),
        _risk_ctx(),
        trading_context=_trading_context(kill_switch=True),
    )
    assert result.passed is True


def test_post_rejects_missing_quote_when_allow_real_order() -> None:
    guard = _guard(kill_switch_v0=True, execution_quote_v0=True)
    result = guard.post(
        _intent(),
        _risk_ctx(),
        confirm_price=Decimal("100"),
        trading_context=_trading_context(
            mode=TradingMode.TESTNET,
            venue="binance_testnet",
            allow_real_order=True,
        ),
        execution_quote=None,
    )
    assert result.passed is False
    assert any("QUOTE" in r.upper() or "quote" in r.lower() for r in result.reasons)


def test_post_accepts_quote_with_quote_id_when_allow_real_order() -> None:
    guard = _guard(kill_switch_v0=True, execution_quote_v0=True)
    quote = ExecutionQuote(
        quote_id="q-1",
        symbol="BTC/USDT",
        venue="binance_testnet",
        price=Decimal("100"),
        ts=datetime.now(timezone.utc),
        source="test",
        stale=False,
    )
    from sigforge.contracts.policy import PortfolioSizingResult

    sizing = PortfolioSizingResult(
        method="equity_pct_v0",
        target_size_pct=Decimal("0.05"),
        authorized_quantity=Decimal("0.15"),
        quote_id="q-1",
    )
    result = guard.post(
        _intent(),
        _risk_ctx(),
        confirm_price=Decimal("100"),
        sizing=sizing,
        trading_context=_trading_context(
            mode=TradingMode.TESTNET,
            venue="binance_testnet",
            allow_real_order=True,
        ),
        execution_quote=quote,
    )
    assert result.passed is True


def _pipeline(tmp_path, **kwargs) -> ExecutionPipeline:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    return ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        **kwargs,
    )


def test_pipeline_guard_off_spine_only_ignores_kill(tmp_path) -> None:
    """C1-FZ-003: spine is unconditional; guard-off still proceeds (kill via guard only)."""
    pipe = _pipeline(tmp_path, risk_guard_v0=False, kill_switch_v0=False)
    pipe.trading_context = _trading_context(kill_switch=True)
    result = pipe.propose(_intent())
    assert result.risk_passed is True
    assert result.approval is not None


def test_pipeline_risk_guard_kill_rejects_open_no_approval(tmp_path) -> None:
    pipe = _pipeline(
        tmp_path,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=False,
    )
    pipe.trading_context = _trading_context(kill_switch=True)
    result = pipe.propose(_intent())
    assert result.risk_passed is False
    assert result.approval is None
    assert result.auto_result is None
