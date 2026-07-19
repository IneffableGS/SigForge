"""WP-M5.3: Builder/Supervisor enforce governance_level when flag on."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.ai_output import AiOutputLevel, GovernanceLevel
from sigforge.contracts.intent import IntentType
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.agents.supervisor import ExecutionSupervisorAgent
from sigforge.layer4_decision.intent_builder import TradeIntentBuilder
from sigforge.layer4_decision.schema import TradeDecision


def _decision(*, action: str = "open_long") -> TradeDecision:
    return TradeDecision(
        symbol="BTC/USDT",
        action=action,
        confidence=0.87654,
        position_size=0.05,
        stop_loss_pct=0.02,
        take_profit_pct=0.06,
        leverage=2,
        rationale="fixed fixture",
    )


def _snapshot() -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[
            OHLCVBar(
                timestamp=1_700_000_000_000,
                open=99.0,
                high=101.0,
                low=98.0,
                close=100.123456789,
                volume=10.0,
            )
        ],
    )


def test_flag_off_builder_ignores_level_m1_compat():
    intent = TradeIntentBuilder(governance_enabled=False).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        governance_level=GovernanceLevel.L2,
    )
    assert intent is not None
    assert intent.intent_type is IntentType.OPEN_LONG


def test_flag_on_ai_missing_level_rejected():
    intent = TradeIntentBuilder(governance_enabled=True).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
    )
    assert intent is None


def test_flag_on_l2_rejected():
    intent = TradeIntentBuilder(governance_enabled=True).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        governance_level=GovernanceLevel.L2,
    )
    assert intent is None


def test_flag_on_l3_accepted():
    intent = TradeIntentBuilder(governance_enabled=True).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        governance_level=GovernanceLevel.L3,
        correlation_id="c1",
    )
    assert intent is not None
    assert intent.intent_type is IntentType.OPEN_LONG
    assert intent.entry is not None
    assert intent.entry.size_pct_equity == Decimal("0.05")


def test_flag_on_legacy_enum_alone_not_sufficient():
    """Passing only legacy AiOutputLevel.INTENT without governance_level → reject."""
    intent = TradeIntentBuilder(governance_enabled=True).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        ai_output_level=AiOutputLevel.INTENT,
    )
    assert intent is None


def test_flag_on_legacy_translated_then_l3_ok():
    from sigforge.contracts.ai_output import to_governance_level

    level = to_governance_level(AiOutputLevel.INTENT)
    intent = TradeIntentBuilder(governance_enabled=True).build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        governance_level=level,
    )
    assert intent is not None


def test_supervisor_flag_on_requires_l3_before_builder():
    sup = ExecutionSupervisorAgent(governance_enabled=True)
    # Without promote: L2 default → no intent
    intent = sup.to_trade_intent(
        _decision(),
        _snapshot(),
        governance_level=GovernanceLevel.L2,
    )
    assert intent is None

    intent_ok = sup.to_trade_intent(
        _decision(),
        _snapshot(),
        governance_level=GovernanceLevel.L3,
    )
    assert intent_ok is not None


def test_supervisor_validate_rejects_non_l3_candidate_when_governance_on():
    sup = ExecutionSupervisorAgent(governance_enabled=True)
    errors = sup.validate_decision(
        _decision(),
        governance_level=GovernanceLevel.L2,
    )
    assert any("L3" in e or "governance" in e.lower() for e in errors)


def test_l2_trade_decision_must_not_become_intent_without_promote():
    """TradeDecision (≤L2) must not enter Policy as TradeIntent under governance."""
    builder = TradeIntentBuilder(governance_enabled=True)
    assert (
        builder.build(
            IntentSource.AI,
            _decision(),
            snapshot=_snapshot(),
            governance_level=GovernanceLevel.L2,
        )
        is None
    )
