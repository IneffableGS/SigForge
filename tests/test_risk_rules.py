"""Phase 3C-2: Risk Rule Engine — pure verdict evaluation (no Safety/Guard)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.layer5_execution.risk.risk_rules import (
    RiskRuleConfig,
    RiskVerdict,
    evaluate_risk,
)
from sigforge.layer5_execution.risk_state import RiskSnapshot


def _snap(
    *,
    daily_pnl_pct: Decimal = Decimal("0"),
    drawdown_pct: Decimal = Decimal("0"),
    trusted: bool = True,
    degraded: bool = False,
) -> RiskSnapshot:
    return RiskSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        equity_usdt=Decimal("1000"),
        balance_usdt=Decimal("1000"),
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={},
        notional_exposure_usdt=Decimal("0"),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=daily_pnl_pct,
        day_start_equity_usdt=Decimal("1000"),
        peak_equity_usdt=Decimal("1000"),
        drawdown_pct=drawdown_pct,
        trusted=trusted,
        degraded=degraded,
        mode="testnet",
    )


CFG = RiskRuleConfig(
    max_daily_loss_pct=Decimal("0.03"),
    max_drawdown_pct=Decimal("0.10"),
    warn_ratio=Decimal("0.8"),
)


def test_within_budget_allow() -> None:
    d = evaluate_risk(_snap(daily_pnl_pct=Decimal("-0.01")), CFG)
    assert d.verdict is RiskVerdict.ALLOW
    assert d.opens_blocked is False


def test_daily_loss_breach_halts() -> None:
    d = evaluate_risk(_snap(daily_pnl_pct=Decimal("-0.04")), CFG)
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "DAILY_LOSS"
    assert d.opens_blocked is True


def test_daily_loss_exact_threshold_halts() -> None:
    # -3% == -max_daily_loss_pct → breach (<=)
    d = evaluate_risk(_snap(daily_pnl_pct=Decimal("-0.03")), CFG)
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "DAILY_LOSS"


def test_daily_loss_warn_zone() -> None:
    # -2.4% is >=80% of -3% but not breached → WARN
    d = evaluate_risk(_snap(daily_pnl_pct=Decimal("-0.025")), CFG)
    assert d.verdict is RiskVerdict.WARN
    assert d.opens_blocked is False


def test_drawdown_breach_halts() -> None:
    d = evaluate_risk(_snap(drawdown_pct=Decimal("0.12")), CFG)
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "MAX_DRAWDOWN"
    assert d.opens_blocked is True


def test_drawdown_exact_threshold_halts() -> None:
    d = evaluate_risk(_snap(drawdown_pct=Decimal("0.10")), CFG)
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "MAX_DRAWDOWN"


def test_drawdown_warn_zone() -> None:
    d = evaluate_risk(_snap(drawdown_pct=Decimal("0.085")), CFG)
    assert d.verdict is RiskVerdict.WARN


def test_degraded_fail_closed_halts() -> None:
    d = evaluate_risk(_snap(trusted=False, degraded=True), CFG)
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "RISK_STATE_DEGRADED"
    assert d.opens_blocked is True


def test_daily_loss_takes_priority_over_drawdown() -> None:
    # both breach; daily loss reported first (deterministic ordering)
    d = evaluate_risk(
        _snap(daily_pnl_pct=Decimal("-0.05"), drawdown_pct=Decimal("0.20")), CFG
    )
    assert d.verdict is RiskVerdict.HALT
    assert d.rule_id == "DAILY_LOSS"


def test_degraded_priority_over_rules() -> None:
    # degraded always fail-closed even if pnl looks fine
    d = evaluate_risk(
        _snap(daily_pnl_pct=Decimal("0.05"), trusted=False, degraded=True), CFG
    )
    assert d.rule_id == "RISK_STATE_DEGRADED"


def test_decision_serializable() -> None:
    d = evaluate_risk(_snap(daily_pnl_pct=Decimal("-0.04")), CFG)
    blob = d.to_dict()
    assert blob["verdict"] == "HALT"
    assert blob["rule_id"] == "DAILY_LOSS"
    assert blob["opens_blocked"] is True
