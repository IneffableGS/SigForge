from datetime import timezone
from decimal import Decimal

from sigforge.application.adapters.forecast_to_prediction import to_prediction
from sigforge.application.adapters.research_to_evidence import to_research_evidence
from sigforge.application.adapters.trade_outcome_to_outcome import (
    from_outcome,
    to_outcome,
)
from sigforge.contracts.adapters import to_risk_verdict
from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.prediction import PredictionDirection
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import KeyEvent, Research
from sigforge.layer7_evolution.schema import TradeOutcome


def _forecast(*, direction_prob: float | None = 0.68) -> Forecast:
    return Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("65000"),
        forecast_return=0.03,
        confidence=0.9,
        volatility=0.2,
        risk_score=0.25,
        trend="up",
        horizon=24,
        direction_prob=direction_prob,
        model_ensemble={
            "baseline": {
                "forecast_return": 0.025,
                "confidence": 0.8,
                "details": {"window": 30},
            }
        },
        model_health={"baseline": "healthy"},
    )


def test_to_prediction_maps_forecast_contract_fields():
    prediction = to_prediction(_forecast())

    assert prediction.prediction_id
    assert prediction.symbol == "BTC/USDT"
    assert prediction.horizon == "24"
    assert prediction.asof.tzinfo is timezone.utc
    assert prediction.direction is PredictionDirection.LONG
    assert prediction.probability == 0.68
    assert prediction.confidence == 0.9
    assert prediction.expected_return == 0.03
    assert prediction.model_outputs[0].model_name == "baseline"
    assert prediction.model_outputs[0].value == 0.025
    assert prediction.model_outputs[0].confidence == 0.8
    assert prediction.model_outputs[0].details == {"window": 30}
    assert prediction.model_health == {"baseline": "healthy"}
    assert prediction.extensions["forecast_price"] == "65000"
    assert prediction.extensions["volatility"] == 0.2
    assert prediction.extensions["risk_score"] == 0.25


def test_to_prediction_maps_all_trends_to_contract_directions():
    expected = {
        "up": PredictionDirection.LONG,
        "down": PredictionDirection.SHORT,
        "flat": PredictionDirection.NEUTRAL,
    }

    for trend, direction in expected.items():
        forecast = _forecast()
        forecast.trend = trend
        assert to_prediction(forecast).direction is direction


def test_to_prediction_none_prob_does_not_keep_full_confidence():
    prediction = to_prediction(_forecast(direction_prob=None))

    assert prediction.probability is None
    assert prediction.confidence <= 0.45
    assert prediction.extensions["degrade_reason"] == "missing_direction_probability"


def test_to_prediction_none_prob_reduces_confidence():
    prediction = to_prediction(_forecast(direction_prob=None))

    assert prediction.confidence < 0.9


def test_to_research_evidence_maps_research_fields():
    research = Research(
        symbol="ETH/USDT",
        sentiment_score=0.4,
        confidence=0.75,
        key_events=[
            KeyEvent(title="upgrade", impact=0.6, source="wire"),
            KeyEvent(title="flows", impact=0.2, source=""),
        ],
        event_impact={"upgrade": 0.6},
        market_summary="constructive",
        news_signal=0.3,
        news_headline_count=4,
    )

    evidence = to_research_evidence(research)

    assert evidence.evidence_id
    assert evidence.symbol == "ETH/USDT"
    assert evidence.asof.tzinfo is timezone.utc
    assert evidence.summary == "constructive"
    assert evidence.sources == ["wire"]
    assert evidence.confidence == 0.75
    assert evidence.extensions["sentiment_score"] == 0.4
    assert evidence.extensions["key_events"][0]["title"] == "upgrade"
    assert evidence.extensions["event_impact"] == {"upgrade": 0.6}
    assert evidence.extensions["news_signal"] == 0.3
    assert evidence.extensions["news_headline_count"] == 4


def test_to_risk_verdict_maps_phase_pass_and_reasons():
    pre = to_risk_verdict(
        RiskCheckResult(passed=False, reasons=["position_limit"], phase="pre")
    )
    post = to_risk_verdict(RiskCheckResult(passed=True, phase="post"))

    assert pre.stage == "PRE"
    assert pre.passed is False
    assert pre.reason_codes == ["position_limit"]
    assert post.stage == "POST"
    assert post.passed is True


def test_trade_outcome_round_trip_maps_supported_fields():
    trade_outcome = TradeOutcome(
        trace_id="trace-1",
        symbol="SOL/USDT",
        success=True,
        side="short",
        pnl_usdt=Decimal("12.34"),
        pnl_pct=0.015,
        regime="trending",
        message="closed",
    )

    outcome = to_outcome(trade_outcome)
    restored = from_outcome(outcome, symbol="SOL/USDT", side="short")

    assert outcome.outcome_id
    assert outcome.correlation_id == "trace-1"
    assert outcome.success is True
    assert outcome.pnl_usdt == Decimal("12.34")
    assert outcome.pnl_pct == Decimal("0.015")
    assert outcome.message == "closed"
    assert outcome.market_regime == "trending"
    assert restored.trace_id == "trace-1"
    assert restored.symbol == "SOL/USDT"
    assert restored.side == "short"
    assert restored.success is True
    assert restored.pnl_usdt == Decimal("12.34")
    assert restored.pnl_pct == 0.015
    assert restored.message == "closed"
    assert restored.regime == "trending"
