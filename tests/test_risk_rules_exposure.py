"""Phase 3D: Exposure / Margin / Position-count rules (pure evaluator)."""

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
    exposure=None,
    position_summary=None,
    notional=Decimal("0"),
    equity=Decimal("1000"),
) -> RiskSnapshot:
    return RiskSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        equity_usdt=equity,
        balance_usdt=equity,
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure=exposure or {},
        notional_exposure_usdt=notional,
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=equity,
        peak_equity_usdt=equity,
        drawdown_pct=Decimal("0"),
        trusted=True,
        degraded=False,
        mode="testnet",
        position_summary=position_summary or [],
    )


CFG = RiskRuleConfig(
    max_daily_loss_pct=Decimal("0.03"),
    max_drawdown_pct=Decimal("0.10"),
    warn_ratio=Decimal("0.8"),
    max_open_positions=3,
    max_position_pct=Decimal("0.08"),
    max_leverage=Decimal("3"),
    max_notional_hard_cap_usdt=Decimal("5000"),
)


def _pos(symbol, size, mark):
    return {"symbol": symbol, "venue_size": str(size), "mark": str(mark)}


# --- POSITION_COUNT ---
def test_position_count_within_allows() -> None:
    exp = {"A": "1", "B": "1", "C": "0"}  # 2 non-zero
    d = evaluate_risk(_snap(exposure=exp), CFG)
    assert d.verdict is RiskVerdict.ALLOW
    assert d.opens_blocked is False


def test_position_count_over_denies_open_no_kill() -> None:
    exp = {"A": "1", "B": "1", "C": "1"}  # 3 == max; next open would exceed
    d = evaluate_risk(_snap(exposure=exp), CFG)
    assert d.rule_id == "POSITION_COUNT"
    assert d.opens_blocked is True
    assert d.verdict is not RiskVerdict.HALT  # deny-open only, not account HALT


# --- POSITION_PCT ---
def test_position_pct_over_denies_open() -> None:
    # single name notional 100*1=100 vs equity 1000 = 10% > 8%
    ps = [_pos("A", Decimal("1"), Decimal("100"))]
    d = evaluate_risk(_snap(position_summary=ps, exposure={"A": "1"}), CFG)
    assert d.rule_id == "POSITION_PCT"
    assert d.opens_blocked is True


def test_position_pct_within_allows() -> None:
    ps = [_pos("A", Decimal("0.5"), Decimal("100"))]  # 50/1000 = 5% < 8%
    d = evaluate_risk(_snap(position_summary=ps, exposure={"A": "0.5"}), CFG)
    assert d.verdict is RiskVerdict.ALLOW


# --- EXPOSURE_NOTIONAL (leverage proxy + hard cap) ---
def test_exposure_leverage_over_denies_open() -> None:
    # notional 4000 vs equity 1000 = 4x > max_leverage 3 -> deny open
    d = evaluate_risk(_snap(notional=Decimal("4000")), CFG)
    assert d.rule_id == "EXPOSURE_NOTIONAL"
    assert d.opens_blocked is True
    assert d.verdict is not RiskVerdict.HALT


def test_exposure_hard_cap_halts() -> None:
    # notional 6000 > hard cap 5000 -> HALT (account level)
    d = evaluate_risk(_snap(notional=Decimal("6000"), equity=Decimal("3000")), CFG)
    assert d.rule_id == "EXPOSURE_NOTIONAL"
    assert d.verdict is RiskVerdict.HALT
    assert d.opens_blocked is True


def test_exposure_within_allows() -> None:
    d = evaluate_risk(_snap(notional=Decimal("2000")), CFG)  # 2x < 3x, < cap
    assert d.verdict is RiskVerdict.ALLOW


# --- Priority: account HALT (daily loss) beats deny-open rules ---
def test_daily_loss_halt_beats_position_count() -> None:
    snap = _snap(exposure={"A": "1", "B": "1", "C": "1"})
    object.__setattr__(snap, "daily_pnl_pct", Decimal("-0.05"))
    d = evaluate_risk(snap, CFG)
    assert d.rule_id == "DAILY_LOSS"
    assert d.verdict is RiskVerdict.HALT
