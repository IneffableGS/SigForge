"""G1: production sizing is risk-budget based; equity-pct is backtest-only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.portfolio.engine import PortfolioEngine
from sigforge.layer5_execution.risk.risk_budget_sizing import (
    RiskBudgetSizingInputs,
    risk_budget_position_size,
)


def _intent(*, risk_budget_pct: Decimal | None, stop_pct: Decimal | None = Decimal("0.02")) -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            risk_budget_pct=risk_budget_pct,
        ),
        exit=ExitSpec(
            stop_loss_pct=stop_pct if stop_pct is not None else Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="risk-budget sizing test",
        leverage=3,
    )


def _context(equity: str = "1000") -> RiskContext:
    return RiskContext(equity_usdt=Decimal(equity), current_price=Decimal("100"))


def test_risk_budget_sizing_math() -> None:
    # notional = equity * risk_pct / stop_distance = 1000 * 0.01 / 0.02 = 500
    result = PortfolioEngine().size(
        _intent(risk_budget_pct=Decimal("0.01")),
        _context(),
    )
    assert result.method == "risk_budget_v1"
    assert result.notional == Decimal("500")
    assert result.authorized_quantity is not None and result.authorized_quantity > 0


def test_zero_stop_fails_closed_in_risk_budget_math() -> None:
    result = risk_budget_position_size(
        RiskBudgetSizingInputs(
            equity_usdt=Decimal("1000"),
            risk_budget_pct=Decimal("0.01"),
            stop_distance_pct=Decimal("0"),
            price=Decimal("100"),
        )
    )
    assert result.rejected is True
    assert result.rejection_reason == "INVALID_STOP_DISTANCE"


def test_missing_risk_budget_fails_closed_no_equity_fallback() -> None:
    result = PortfolioEngine().size(_intent(risk_budget_pct=None), _context())
    assert result.method == "rejected"
    assert result.notional is None


def test_equity_pct_only_when_explicit() -> None:
    intent = _intent(risk_budget_pct=Decimal("0.01"))
    result = PortfolioEngine().size(intent, _context(), method="equity_pct_v0")
    assert result.method == "equity_pct_v0"
    assert result.notional == Decimal("1000") * Decimal("0.05") * Decimal("3")


def test_leverage_cap_is_a_constraint() -> None:
    from sigforge.contracts.policy import RiskVerdict

    pre = RiskVerdict(stage="PRE", passed=True, constraints={"leverage_cap": 2})
    result = PortfolioEngine().size(
        _intent(risk_budget_pct=Decimal("0.01")),
        _context(),
        pre=pre,
    )
    assert result.method == "risk_budget_v1"
    assert result.leverage_cap == 2
