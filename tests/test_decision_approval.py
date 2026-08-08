"""Phase AL-3.3: Decision Approval Layer + intent boundary bridge tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.alpha_decision import (
    AlphaDecision,
    AlphaDecisionStatus,
)
from sigforge.contracts.intent import IntentType
from sigforge.layer7_evolution.alpha.capital_allocator import (
    CapitalAllocation,
    CapitalAllocationConstraint,
)
from sigforge.layer7_evolution.alpha.decision_approval import (
    AlphaDecisionIntentAdapter,
    DecisionApprovalLayer,
)


def _decision(
    *,
    status: AlphaDecisionStatus = AlphaDecisionStatus.VALIDATED,
    valid_until: datetime | None = None,
) -> AlphaDecision:
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    return AlphaDecision(
        decision_id="d1",
        strategy_id="momentum",
        symbol="BTC/USDT",
        direction="long",
        confidence=0.6,
        recommended_allocation={"momentum": 0.6},
        reason_codes=["GATE_PASSED"],
        status=status,
        timestamp=now,
        valid_until=valid_until or (now + timedelta(hours=1)),
    )


def _layer() -> DecisionApprovalLayer:
    fixed_now = datetime(2026, 8, 8, tzinfo=timezone.utc)
    return DecisionApprovalLayer(now_fn=lambda: fixed_now)


def _allocation(decision: AlphaDecision) -> CapitalAllocation:
    return CapitalAllocationConstraint().apply(decision, equity_usdt=1000.0)


def test_submit_then_approve_flow() -> None:
    layer = _layer()
    layer.submit(_decision())
    assert len(layer.list_pending()) == 1
    approved = layer.approve("d1")
    assert approved.status == AlphaDecisionStatus.APPROVED
    assert layer.list_pending() == []


def test_draft_cannot_submit() -> None:
    layer = _layer()
    with pytest.raises(ValueError):
        layer.submit(_decision(status=AlphaDecisionStatus.DRAFT))


def test_reject_flow() -> None:
    layer = _layer()
    layer.submit(_decision())
    rejected = layer.reject("d1")
    assert rejected.status == AlphaDecisionStatus.REJECTED
    with pytest.raises(ValueError):
        layer.approve("d1")


def test_expire_flow() -> None:
    layer = _layer()
    layer.submit(_decision())
    expired = layer.expire("d1")
    assert expired.status == AlphaDecisionStatus.EXPIRED


def test_stale_decision_cannot_approve() -> None:
    layer = _layer()
    layer.submit(
        _decision(
            valid_until=datetime(2020, 1, 1, tzinfo=timezone.utc)
        )
    )
    with pytest.raises(ValueError):
        layer.approve("d1")


def test_no_auto_approve() -> None:
    # Approval must be explicit: validated stays validated until approve().
    layer = _layer()
    submitted = layer.submit(_decision())
    assert submitted.status == AlphaDecisionStatus.VALIDATED


def test_non_approved_decision_cannot_build_intent() -> None:
    adapter = AlphaDecisionIntentAdapter()
    decision = _decision(status=AlphaDecisionStatus.VALIDATED)
    with pytest.raises(ValueError):
        adapter.to_trade_intent(decision, _allocation(decision))


def test_approved_decision_builds_intent() -> None:
    adapter = AlphaDecisionIntentAdapter()
    decision = _decision(status=AlphaDecisionStatus.APPROVED)
    intent = adapter.to_trade_intent(decision, _allocation(decision))
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.symbol == "BTC/USDT"
    assert intent.confidence == 0.6
    assert intent.entry.size_pct_equity == Decimal("0.012")
    assert intent.strategy_source == {
        "strategy_id": "momentum",
        "decision_id": "d1",
    }
    assert intent.correlation_id == "d1"
    assert intent.agent_votes["alpha_gateway"]["decision_id"] == "d1"


def test_out_of_bounds_allocation_blocks_intent() -> None:
    adapter = AlphaDecisionIntentAdapter()
    decision = _decision(status=AlphaDecisionStatus.APPROVED)
    bad = CapitalAllocation(
        decision_id="d1",
        strategy_id="momentum",
        symbol="BTC/USDT",
        direction="long",
        size_pct_equity=0.5,
        leverage_cap=1,
    )
    with pytest.raises(ValueError):
        adapter.to_trade_intent(decision, bad)
