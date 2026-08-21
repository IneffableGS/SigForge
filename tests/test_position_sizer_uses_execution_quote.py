"""WP-05: PositionSizer binds ExecutionQuote.quote_id; RiskGuard.post enforces it."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.policy import RiskVerdict
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.portfolio.engine import PortfolioEngine, PositionSizer
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.sizing import compute_order_amount


def _intent(*, size_pct: Decimal = Decimal("0.05"), leverage: int = 1) -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=size_pct),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=leverage,
    )


def _risk_ctx(
    *,
    equity: Decimal = Decimal("300"),
    price: Decimal = Decimal("100"),
) -> RiskContext:
    return RiskContext(equity_usdt=equity, current_price=price)


def _quote(**overrides) -> ExecutionQuote:
    base = dict(
        quote_id="q-btc-001",
        symbol="BTC/USDT",
        venue="binance_testnet",
        price=Decimal("200"),
        ts=datetime.now(timezone.utc),
        source="test",
        stale=False,
    )
    base.update(overrides)
    return ExecutionQuote(**base)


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


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def test_position_sizer_is_sizing_role_not_veto() -> None:
    sizer = PositionSizer(execution_quote_v0=True)
    assert hasattr(sizer, "size")
    assert not hasattr(sizer, "pre")
    assert not hasattr(sizer, "post")
    assert not hasattr(sizer, "pre_check")


def test_position_sizer_binds_quote_id_when_flag_on() -> None:
    sizer = PositionSizer(execution_quote_v0=True)
    quote = _quote(quote_id="q-bind-1", price=Decimal("200"))
    result = sizer.size(
        _intent(),
        _risk_ctx(price=Decimal("100")),
        execution_quote=quote,
        method="equity_pct_v0",
    )

    assert result.quote_id == "q-bind-1"
    expected = compute_order_amount(
        Decimal("300"), Decimal("0.05"), Decimal("200"), 1
    )
    assert result.authorized_quantity == expected
    assert result.method == "equity_pct_v0"


def test_position_sizer_flag_off_ignores_quote_price() -> None:
    sizer = PositionSizer(execution_quote_v0=False)
    quote = _quote(quote_id="q-ignored", price=Decimal("200"))
    result = sizer.size(
        _intent(),
        _risk_ctx(price=Decimal("100")),
        execution_quote=quote,
        method="equity_pct_v0",
    )

    expected = compute_order_amount(
        Decimal("300"), Decimal("0.05"), Decimal("100"), 1
    )
    assert result.authorized_quantity == expected
    assert result.quote_id is None


def test_portfolio_engine_still_sizes_without_quote() -> None:
    result = PortfolioEngine().size(
        _intent(), _risk_ctx(), method="equity_pct_v0"
    )
    assert result.authorized_quantity is not None
    assert result.quote_id is None


def test_sizer_missing_quote_id_post_rejects_when_allow_real_order() -> None:
    """Sizer may return without quote_id; RiskGuard.post hard-rejects for real orders."""
    sizer = PositionSizer(execution_quote_v0=True)
    sizing = sizer.size(_intent(), _risk_ctx(), execution_quote=None)
    assert sizing.quote_id is None

    guard = RiskGuard(
        RiskEngine(_limits(), use_trading_state=True),
        kill_switch_v0=True,
        execution_quote_v0=True,
    )
    post = guard.post(
        _intent(),
        _risk_ctx(),
        confirm_price=Decimal("100"),
        sizing=sizing,
        trading_context=_trading_context(allow_real_order=True),
        execution_quote=None,
    )
    assert post.passed is False


def test_sizer_with_quote_passes_guard_post() -> None:
    quote = _quote()
    sizer = PositionSizer(execution_quote_v0=True)
    sizing = sizer.size(
        _intent(), _risk_ctx(), execution_quote=quote, method="equity_pct_v0"
    )
    assert sizing.quote_id == quote.quote_id

    guard = RiskGuard(
        RiskEngine(_limits(), use_trading_state=True),
        kill_switch_v0=True,
        execution_quote_v0=True,
    )
    post = guard.post(
        _intent(),
        _risk_ctx(),
        confirm_price=quote.price,
        sizing=sizing,
        trading_context=_trading_context(allow_real_order=True),
        execution_quote=quote,
    )
    assert post.passed is True


def test_position_sizer_applies_leverage_cap_from_pre() -> None:
    sizer = PositionSizer(execution_quote_v0=True)
    quote = _quote(price=Decimal("100"))
    pre = RiskVerdict(stage="PRE", passed=True, constraints={"leverage_cap": 2})
    result = sizer.size(
        _intent(leverage=5),
        _risk_ctx(),
        pre=pre,
        execution_quote=quote,
        method="equity_pct_v0",
    )
    assert result.leverage_cap == 2
    assert result.quote_id == quote.quote_id
