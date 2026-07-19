"""WP-07 / T6 precursor: stale ExecutionQuote hard-rejects opens on testnet/live."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.exchange.execution_quotes import (
    evaluate_quote_staleness,
    fetch_execution_quote,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-stale-1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=1,
    )


def _trading_context(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("50000")
        ),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _quote(**overrides) -> ExecutionQuote:
    base = dict(
        quote_id="q-1",
        symbol="BTC/USDT",
        venue="binance_testnet",
        price=Decimal("100"),
        ts=datetime.now(timezone.utc),
        source="test",
        stale=False,
    )
    base.update(overrides)
    return ExecutionQuote(**base)


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.1,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.05,
        max_open_positions=3,
        approval_timeout_sec=3600,
        price_drift_pct=0.01,
        max_leverage=5,
    )


def _guard(*, execution_quote_v0: bool = True) -> RiskGuard:
    return RiskGuard(
        RiskEngine(_limits()),
        kill_switch_v0=False,
        execution_quote_v0=execution_quote_v0,
    )


def _sizing(quote_id: str = "q-1") -> PortfolioSizingResult:
    return PortfolioSizingResult(
        method="equity_pct_v0",
        target_size_pct=Decimal("0.05"),
        authorized_quantity=Decimal("0.05"),
        quote_id=quote_id,
    )


def test_execution_quote_max_age_setting_default() -> None:
    settings = ExecutionSettings()
    assert settings.execution_quote_max_age_ms == 5000
    assert settings.adapter_idempotency_v0 is False
    assert settings.execution_quote_v0 is False


def test_fetch_execution_quote_from_fake_venue() -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("123.45")})
    quote = fetch_execution_quote(
        ex,
        symbol="BTC/USDT",
        venue="fake",
        max_age_ms=5000,
    )
    assert quote.symbol == "BTC/USDT"
    assert quote.venue == "fake"
    assert quote.price == Decimal("123.45")
    assert quote.quote_id
    assert quote.stale is False


def test_evaluate_quote_staleness_marks_aged_quote() -> None:
    old = _quote(ts=datetime.now(timezone.utc) - timedelta(seconds=10))
    aged = evaluate_quote_staleness(old, max_age_ms=5000)
    assert aged.stale is True

    fresh = evaluate_quote_staleness(
        _quote(ts=datetime.now(timezone.utc)),
        max_age_ms=5000,
    )
    assert fresh.stale is False


def test_stale_quote_hard_rejects_open_on_testnet_when_flag_on() -> None:
    guard = _guard(execution_quote_v0=True)
    result = guard.post(
        _intent(IntentType.OPEN_LONG),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        sizing=_sizing(),
        trading_context=_trading_context(mode=TradingMode.TESTNET),
        execution_quote=_quote(stale=True),
    )
    assert result.passed is False
    assert any("STALE" in r.upper() for r in result.reasons)


def test_stale_quote_hard_rejects_open_on_live_when_flag_on() -> None:
    guard = _guard(execution_quote_v0=True)
    result = guard.post(
        _intent(IntentType.OPEN_SHORT),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        sizing=_sizing(),
        trading_context=_trading_context(
            mode=TradingMode.LIVE,
            venue="binance_live",
            allow_real_order=True,
        ),
        execution_quote=_quote(venue="binance_live", stale=True),
    )
    assert result.passed is False
    assert any("STALE" in r.upper() for r in result.reasons)


def test_fresh_quote_passes_post_on_testnet() -> None:
    guard = _guard(execution_quote_v0=True)
    result = guard.post(
        _intent(),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        sizing=_sizing(),
        trading_context=_trading_context(mode=TradingMode.TESTNET),
        execution_quote=_quote(stale=False),
    )
    assert result.passed is True


def test_stale_quote_ignored_when_execution_quote_flag_off() -> None:
    guard = _guard(execution_quote_v0=False)
    result = guard.post(
        _intent(),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        trading_context=_trading_context(mode=TradingMode.TESTNET),
        execution_quote=_quote(stale=True),
    )
    assert result.passed is True


def test_stale_does_not_hard_reject_close_on_testnet() -> None:
    guard = _guard(execution_quote_v0=True)
    result = guard.post(
        _intent(IntentType.CLOSE),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        sizing=_sizing(),
        trading_context=_trading_context(mode=TradingMode.TESTNET),
        execution_quote=_quote(stale=True),
    )
    assert result.passed is True


def test_paper_stale_open_not_hard_rejected() -> None:
    guard = _guard(execution_quote_v0=True)
    result = guard.post(
        _intent(),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        trading_context=_trading_context(
            mode=TradingMode.PAPER,
            venue="fake",
            allow_real_order=False,
        ),
        execution_quote=_quote(venue="fake", stale=True),
    )
    assert result.passed is True
