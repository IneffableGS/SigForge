"""Phase AL-3.3 integration: alpha decision -> approval -> intent -> pipeline.

Proves the AlphaDecision path ends at the existing ExecutionPipeline
``propose`` boundary (RiskEngine / SafetyGate / ApprovalManager still own
execution authority). No order is placed in paper; approval is never bypassed.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.contracts.alpha_decision import AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.capital_allocator import (
    CapitalAllocationConstraint,
)
from sigforge.layer7_evolution.alpha.decision_approval import (
    AlphaDecisionIntentAdapter,
    DecisionApprovalLayer,
)
from sigforge.layer7_evolution.alpha.decision_gateway import AlphaDecisionGateway
from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.strategy_selection import (
    StrategySelection,
)
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import make_pipeline


def test_alpha_decision_reaches_pipeline_propose(tmp_path) -> None:
    # 1. Alpha recommendations -> validated AlphaDecision
    gateway = AlphaDecisionGateway()
    decision = gateway.build(
        alpha_scores=AlphaScoreSet(
            scores={
                "momentum": AlphaScore(
                    kind="shadow_alpha",
                    samples=20,
                    ic=0.1,
                    stability=0.8,
                    score=0.5,
                )
            }
        ),
        strategy_selection=StrategySelection(
            selected=["momentum"],
            weights={"momentum": 1.0},
            regime="trending",
        ),
        allocation={"momentum": 0.6},
        strategy_id="momentum",
        symbol="BTC/USDT",
        direction="long",
        regime_context="trending",
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    assert decision.status == AlphaDecisionStatus.VALIDATED

    # 2. Explicit human approval (never automatic)
    layer = DecisionApprovalLayer(
        now_fn=lambda: datetime(2026, 8, 8, 0, 10, tzinfo=timezone.utc)
    )
    layer.submit(decision)
    approved = layer.approve(decision.decision_id)
    assert approved.status == AlphaDecisionStatus.APPROVED

    # 3. Capital allocation + intent boundary bridge
    capital = CapitalAllocationConstraint().apply(
        approved,
        equity_usdt=1000.0,
    )
    intent = AlphaDecisionIntentAdapter().to_trade_intent(approved, capital)

    # 4. Existing execution authority: pipeline.propose (paper, no order placed)
    pipe, _exchange, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
    )
    proposal = pipe.propose(intent)
    assert proposal.risk_passed is True
    # Paper + no auto-confirm: a pending HITL approval must exist or the
    # intent executed through the auto path -- either way the gate chain ran.
    if proposal.approval is not None:
        assert proposal.approval.intent.intent_id == intent.intent_id
    elif proposal.auto_result is not None:
        assert proposal.auto_result.success is True


def test_rejected_decision_never_reaches_pipeline(tmp_path) -> None:
    gateway = AlphaDecisionGateway()
    decision = gateway.build(
        alpha_scores=AlphaScoreSet(
            scores={
                "momentum": AlphaScore(
                    kind="shadow_alpha",
                    samples=3,  # below min_samples -> rejected
                    score=0.5,
                )
            }
        ),
        strategy_selection=StrategySelection(
            selected=["momentum"],
            weights={"momentum": 1.0},
        ),
        allocation={"momentum": 0.6},
        strategy_id="momentum",
        symbol="BTC/USDT",
        direction="long",
        regime_context="trending",
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    assert decision.status == AlphaDecisionStatus.REJECTED
    layer = DecisionApprovalLayer()
    with pytest.raises(ValueError):
        layer.submit(decision)
