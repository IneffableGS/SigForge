from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts import (
    AiOutputLevel,
    AlphaAssessment,
    IntentSource,
    ModelOutput,
    OrderCommand,
    Outcome,
    PolicyVerdict,
    PolicyVerdictPartial,
    PortfolioSizingResult,
    Prediction,
    PredictionDirection,
    ResearchEvidence,
    RiskVerdict,
    SignalBundle,
)


def test_prediction_has_no_order_action_enum():
    assert {direction.value for direction in PredictionDirection} == {
        "LONG",
        "SHORT",
        "NEUTRAL",
    }
    assert "BUY" not in PredictionDirection.__members__
    assert "SELL" not in PredictionDirection.__members__

    prediction = Prediction(
        prediction_id="pred-1",
        symbol="BTC/USDT",
        horizon="1h",
        asof=datetime.now(timezone.utc),
        direction=PredictionDirection.LONG,
        probability=0.63,
        confidence=0.72,
        expected_return=0.03,
        model_outputs=[ModelOutput(model_name="baseline", value=0.03)],
    )
    assert not hasattr(prediction, "order_action")


def test_order_command_has_requested_and_authorized_size():
    command = OrderCommand(
        command_id="cmd-1",
        intent_id="intent-1",
        policy_verdict_ref="partial-1",
        symbol="BTC/USDT",
        side="long",
        order_type="market",
        requested_size_pct=Decimal("0.05"),
        authorized_quantity=Decimal("0.001"),
    )
    assert command.requested_size_pct == Decimal("0.05")
    assert command.authorized_quantity == Decimal("0.001")


def test_policy_partial_rejects_empty_stub_allow():
    with pytest.raises(ValidationError):
        PolicyVerdictPartial(
            partial_id="partial-1",
            intent_id="intent-1",
            allowed=True,
        )

    with pytest.raises(ValidationError):
        PolicyVerdictPartial(
            partial_id="partial-1",
            intent_id="intent-1",
            risk_pre=RiskVerdict(stage="PRE", passed=False),
            allowed=True,
        )

    verdict = PolicyVerdictPartial(
        partial_id="partial-1",
        intent_id="intent-1",
        risk_pre=RiskVerdict(stage="PRE", passed=True),
        allowed=True,
    )
    assert verdict.allowed is True


def test_outcome_has_market_regime_and_quality_fields():
    outcome = Outcome(outcome_id="outcome-1")
    assert outcome.market_regime == ""
    assert outcome.prediction_accuracy is None
    assert outcome.alpha_quality is None
    assert outcome.risk_decision_quality is None
    assert outcome.execution_quality is None


def test_supporting_spine_contracts_are_constructible():
    research = ResearchEvidence(
        evidence_id="research-1",
        symbol="BTC/USDT",
        asof=datetime.now(timezone.utc),
        summary="constructive",
    )
    alpha = AlphaAssessment(
        assessment_id="alpha-1",
        prediction_ref="pred-1",
        score=0.8,
    )
    signal = SignalBundle(
        signal_id="signal-1",
        symbol="BTC/USDT",
        direction=PredictionDirection.LONG,
        alpha_ref="alpha-1",
        confidence=0.7,
    )
    assert research.symbol == signal.symbol
    assert alpha.prediction_ref == "pred-1"


def test_full_policy_verdict_can_express_sizing_and_risk_stages():
    verdict = PolicyVerdict(
        verdict_id="verdict-1",
        intent_id="intent-1",
        risk_pre=RiskVerdict(stage="PRE", passed=True),
        sizing=PortfolioSizingResult(
            target_size_pct=Decimal("0.04"),
            method="fixed_fraction",
        ),
        risk_post=RiskVerdict(stage="POST", passed=True),
        allowed=True,
    )
    assert verdict.sizing.target_size_pct == Decimal("0.04")


def test_governance_enums_include_required_values():
    assert {"SIGNAL", "AI", "HUMAN", "EXTERNAL"} <= {
        source.value for source in IntentSource
    }
    assert list(AiOutputLevel)
