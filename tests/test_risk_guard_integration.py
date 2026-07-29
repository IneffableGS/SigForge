"""Phase 3C-3: RiskGuard + RiskDecision integration (requires pydantic/pytest)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.execution import RiskContext
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.risk_rules import RiskDecision, RiskVerdict


class FakeEngine:
    def pre_check(self, intent, context):
        from sigforge.contracts.execution import RiskCheckResult
        return RiskCheckResult(passed=True, reasons=[], phase="pre")


def _intent(intent_type=IntentType.OPEN_LONG):
    return TradeIntent(
        intent_id="i1",
        intent_type=intent_type,
        symbol="BTC/USDT",
        confidence=0.7,
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _ctx():
    return RiskContext(
        equity_usdt=Decimal("1000"),
        current_price=Decimal("100"),
        daily_pnl_pct=Decimal("0"),
        open_position_count=0,
        trading_halted=False,
    )


def test_risk_rules_flag_off_no_block() -> None:
    """With risk_rules_v0=False, no Risk verdict blocks opens."""
    guard = RiskGuard(FakeEngine(), risk_rules_v0=False)
    result = guard.pre(_intent(), _ctx())
    assert result.passed is True


def test_risk_rules_flag_on_with_halt_blocks() -> None:
    """With risk_rules_v0=True and HALT decision, opens denied."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="DAILY_LOSS",
            reason="Loss limit breached",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(IntentType.OPEN_LONG), _ctx())
    assert result.passed is False
    assert "DAILY_LOSS" in str(result.reasons)


def test_risk_rules_allow_permit_opens() -> None:
    """ALLOW verdict permits opens."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.ALLOW,
            rule_id="OK",
            reason="Within budget",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(IntentType.OPEN_LONG), _ctx())
    assert result.passed is True


def test_risk_rules_warn_permit_opens() -> None:
    """WARN verdict permits opens (soft-only)."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.WARN,
            rule_id="DAILY_LOSS",
            reason="Approaching loss limit",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(IntentType.OPEN_LONG), _ctx())
    assert result.passed is True


def test_risk_rules_close_never_blocked() -> None:
    """CLOSE/REDUCE intents bypass Risk rule checks (close always allowed)."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="DAILY_LOSS",
            reason="Breached",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(IntentType.CLOSE), _ctx())
    assert result.passed is True


def test_risk_rules_add_blocked_on_halt() -> None:
    """ADD intents blocked under HALT (open new risk)."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="MAX_DRAWDOWN",
            reason="DD breached",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(IntentType.ADD), _ctx())
    assert result.passed is False
    assert "MAX_DRAWDOWN" in str(result.reasons)


def test_risk_rules_post_also_denies() -> None:
    """post() phase also enforces Risk rule HALT."""

    def provider():
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="X",
            reason="t",
        )

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.post(_intent(), _ctx())
    assert result.passed is False


def test_risk_decision_provider_none_no_block() -> None:
    """When provider returns None, no block (no decision available yet)."""

    def provider():
        return None

    guard = RiskGuard(
        FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=provider,
    )
    result = guard.pre(_intent(), _ctx())
    assert result.passed is True
