from decimal import Decimal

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


def test_builder_maps_open_long_decision_with_ai_source():
    intent = TradeIntentBuilder().build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        agent_votes={"analyst": "long"},
        dissent=["bearish risk"],
    )

    assert intent is not None
    assert intent.symbol == "BTC/USDT"
    assert intent.intent_type is IntentType.OPEN_LONG
    assert intent.intent_source is IntentSource.AI
    assert intent.confidence == 0.877
    assert intent.entry is not None
    assert intent.entry.price == Decimal("100.12345679")
    assert intent.entry.size_pct_equity == Decimal("0.05")
    assert intent.exit.stop_loss_pct == Decimal("0.02")
    assert intent.exit.take_profit_pct == Decimal("0.06")
    assert intent.agent_votes == {"analyst": "long"}
    assert intent.dissent == ["bearish risk"]
    assert intent.thesis_summary == "fixed fixture"
    assert intent.leverage == 2


def test_builder_returns_none_for_hold():
    assert (
        TradeIntentBuilder().build(
            IntentSource.AI,
            _decision(action="hold"),
            snapshot=_snapshot(),
        )
        is None
    )


def test_builder_attaches_traceability_references():
    intent = TradeIntentBuilder().build(
        IntentSource.AI,
        _decision(),
        snapshot=_snapshot(),
        prediction_ref="prediction-1",
        signal_ref="signal-1",
        correlation_id="correlation-1",
    )

    assert intent is not None
    assert intent.prediction_ref == "prediction-1"
    assert intent.signal_ref == "signal-1"
    assert intent.correlation_id == "correlation-1"


def test_supervisor_delegation_preserves_existing_mapping():
    intent = ExecutionSupervisorAgent().to_trade_intent(
        _decision(),
        _snapshot(),
        agent_votes={"analyst": "long"},
        dissent=["bearish risk"],
    )

    assert intent is not None
    assert intent.symbol == "BTC/USDT"
    assert intent.intent_type is IntentType.OPEN_LONG
    assert intent.entry is not None
    assert intent.entry.size_pct_equity == Decimal("0.05")
    assert intent.intent_source is IntentSource.AI
