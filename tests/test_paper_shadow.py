"""PHASE 11 harness: simulated fills, lifecycle, equity curve, promotion evidence."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer7_evolution.research.paper_shadow import (
    EquityCurve,
    PaperShadowRunner,
    SimulatedFillAdapter,
    evaluate_promotion_evidence,
)


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="shadow-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            risk_budget_pct=Decimal("0.01"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="shadow",
    )


def test_simulated_fill_math() -> None:
    adapter = SimulatedFillAdapter()
    fill = adapter.fill(intent=_intent(), market_price=Decimal("100"), quantity=Decimal("5"))
    assert fill.fill_price == Decimal("100")
    # fee = notional 500 * 5bps / 10000 = 0.25
    assert fill.fee_usdt == Decimal("0.25")
    assert fill.spread_bps is None  # UNKNOWN, never 0


def test_runner_end_to_end_without_real_orders() -> None:
    runner = PaperShadowRunner()
    result = runner.run_trade(
        intent=_intent(),
        market_price=Decimal("100"),
        entry_equity=Decimal("1000"),
        exit_price=Decimal("101"),
        quantity=Decimal("5"),
    )
    assert "position_id" in result
    assert result["position_id"] == "shadow-shadow-1"
    assert result["net_pnl_usdt"] == Decimal("5") - Decimal("0.25")
    assert len(runner.controller.manager.position_ids()) == 1
    assert runner.controller.manager.get("shadow-shadow-1").state.value == "closed"


def test_equity_curve_drawdown_and_compounding() -> None:
    curve = EquityCurve()
    curve.append(equity_usdt=Decimal("1000"), net_pnl_usdt=Decimal("0"))
    curve.append(equity_usdt=Decimal("900"), net_pnl_usdt=Decimal("-100"))
    curve.append(equity_usdt=Decimal("950"), net_pnl_usdt=Decimal("50"))
    assert curve.max_drawdown_pct() == 10.0
    assert curve.compounding_viable() is False
    assert curve.compounding_viable(min_growth_per_period_pct=Decimal("0")) is False


def test_promotion_evidence_completeness() -> None:
    present = {
        "manifest": True,
        "backtest_disclosure": True,
        "oos_ic": True,
        "governance_pass": True,
        "risk_evidence": True,
        "tca": True,
        "live_preflight": True,
        "human_approval": True,
    }
    assert evaluate_promotion_evidence("small_live", present).complete() is True
    assert evaluate_promotion_evidence("small_live", {}).complete() is False
