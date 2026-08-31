"""M3 S3 — Risk split + explainability (flag retired; RiskEngine seam dormant)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.adapters.risk_to_verdict import to_risk_verdict
from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult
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


def _ctx(**overrides) -> RiskContext:
    base = dict(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    base.update(overrides)
    return RiskContext(**base)


def test_risk_split_v0_defaults_false():
    assert not hasattr(ExecutionSettings(), "risk_split_v0")


def test_split_reject_exposes_stable_rule_id_in_reason_codes():
    engine = RiskEngine(_limits(), use_split=True)
    result = engine.pre_check(_intent(), _ctx(trading_halted=True))
    assert result.passed is False
    verdict = to_risk_verdict(result)
    assert "TRADING_HALTED" in verdict.reason_codes
    assert verdict.details.get("rule_ids") == ["TRADING_HALTED"] or "TRADING_HALTED" in (
        verdict.details.get("rule_ids") or []
    )


def test_split_post_oversized_sizing_rejects_max_position_pct():
    engine = RiskEngine(_limits(max_position_pct=0.08), use_split=True)
    sizing = PortfolioSizingResult(
        target_size_pct=Decimal("0.15"),
        method="test",
    )
    result = engine.post_check(_intent(), _ctx(), sizing=sizing)
    assert result.passed is False
    verdict = to_risk_verdict(result)
    assert "MAX_POSITION_PCT" in verdict.reason_codes


def test_legacy_vs_split_passed_parity_pass_and_fail():
    limits = _limits()
    legacy = RiskEngine(limits, use_split=False)
    split = RiskEngine(limits, use_split=True)

    clean_intent = _intent()
    clean_ctx = _ctx()
    assert legacy.pre_check(clean_intent, clean_ctx).passed is True
    assert split.pre_check(clean_intent, clean_ctx).passed is True
    assert (
        legacy.pre_check(clean_intent, clean_ctx).passed
        == split.pre_check(clean_intent, clean_ctx).passed
    )

    fail_ctx = _ctx(trading_halted=True)
    assert legacy.pre_check(clean_intent, fail_ctx).passed is False
    assert split.pre_check(clean_intent, fail_ctx).passed is False
    assert (
        legacy.pre_check(clean_intent, fail_ctx).passed
        == split.pre_check(clean_intent, fail_ctx).passed
    )


def test_split_modules_exist():
    from sigforge.layer5_execution.risk import decision, exposure, rules

    assert hasattr(exposure, "ExposureSnapshot")
    assert hasattr(exposure, "calculate_exposure")
    assert hasattr(rules, "RuleHit")
    assert hasattr(rules, "evaluate_pre_rules")
    assert hasattr(rules, "evaluate_post_rules")
    assert hasattr(decision, "to_check_result")
