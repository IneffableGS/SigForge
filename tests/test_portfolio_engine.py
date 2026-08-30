from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.policy import RiskVerdict
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.portfolio.engine import PortfolioEngine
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


def _context(
    *,
    equity: Decimal = Decimal("300"),
    price: Decimal = Decimal("100"),
) -> RiskContext:
    return RiskContext(equity_usdt=equity, current_price=price)


def test_portfolio_engine_size_returns_authorized_quantity():
    intent = _intent(size_pct=Decimal("0.05"), leverage=1)
    context = _context(equity=Decimal("300"), price=Decimal("100"))
    suggested = intent.entry.size_pct_equity

    result = PortfolioEngine().size(intent, context, method="equity_pct_v0")

    assert result.method == "equity_pct_v0"
    assert result.method  # non-empty
    assert result.authorized_quantity is not None or result.target_size_pct is not None
    assert result.target_size_pct == suggested
    expected_qty = compute_order_amount(
        context.equity_usdt, suggested, context.current_price, intent.leverage
    )
    assert result.authorized_quantity == expected_qty
    assert result.notional == context.equity_usdt * suggested * Decimal(intent.leverage)
    # Intent suggestion must remain unchanged (engine owns authorized fields)
    assert intent.entry.size_pct_equity == suggested


def test_portfolio_engine_applies_leverage_cap_from_pre():
    intent = _intent(size_pct=Decimal("0.05"), leverage=5)
    context = _context(equity=Decimal("300"), price=Decimal("100"))
    pre = RiskVerdict(
        stage="PRE",
        passed=True,
        constraints={"leverage_cap": 2},
    )

    result = PortfolioEngine().size(intent, context, pre=pre, method="equity_pct_v0")

    assert result.leverage_cap == 2
    assert result.method == "equity_pct_v0"
    expected_qty = compute_order_amount(
        context.equity_usdt,
        intent.entry.size_pct_equity,
        context.current_price,
        2,  # clamped by leverage_cap
    )
    assert result.authorized_quantity == expected_qty
    assert intent.leverage == 5  # intent not mutated


def test_portfolio_engine_is_hard_sizing_not_agent():
    """Boundary doc/test: final size comes from PortfolioEngine module path."""
    import sigforge.layer5_execution.portfolio as portfolio_pkg
    import sigforge.layer5_execution.portfolio.engine as pe

    assert hasattr(pe, "PortfolioEngine")
    assert hasattr(portfolio_pkg, "PortfolioEngine")


def test_portfolio_engine_v0_flag_retired():
    assert not hasattr(ExecutionSettings(), "portfolio_engine_v0")
