"""F5: every PREDICTION evidence entry carries sentiment + event_shock."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.decision_pipeline import enrich_forecast_event_payload
from sigforge.core.events.envelope import EventEnvelope
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector


def _forecast() -> Forecast:
    return Forecast(
        symbol="SOL/USDT",
        forecast_price=Decimal("75.86"),
        forecast_return=0.01,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.1,
        trend="up",
        horizon=12,
        direction_prob=0.55,
    )


def _snapshot(meta: dict | None = None) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=[],
        metadata=meta or {},
    )


def test_forecast_event_payload_carries_contracts() -> None:
    meta = {
        "sentiment_assessment": {"direction": "short"},
        "event_shock": {"tier": "none"},
    }
    payload = enrich_forecast_event_payload(_forecast(), _snapshot(meta))
    assert payload["extensions"]["sentiment_assessment"] == {"direction": "short"}
    assert payload["extensions"]["event_shock"] == {"tier": "none"}
    assert payload["extensions"]["contract_source"] == "forecast_event"


def test_forecast_event_payload_additive_when_contracts_absent() -> None:
    payload = enrich_forecast_event_payload(_forecast(), _snapshot({}))
    assert payload["extensions"]["sentiment_assessment"] is None
    assert payload["extensions"]["event_shock"] is None
    assert "forecast_price" in payload  # original forecast fields preserved


@pytest.mark.asyncio
async def test_projector_pr_prediction_keeps_contracts(tmp_path) -> None:
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    meta = {
        "sentiment_assessment": {"direction": "short", "score": -0.2},
        "event_shock": {"tier": "medium", "block_all_opens": False},
    }
    env = EventEnvelope(
        event_type="forecast",
        correlation_id="c1",
        producer="app",
        schema_version="v1",
        payload=enrich_forecast_event_payload(_forecast(), _snapshot(meta)),
        event_id="forecast-1",
    )
    assert (await proj.project(env)).status == "applied"
    chain = ledger.get_chain("c1")
    pred = [x for x in chain if x["stage"] == "PREDICTION"]
    assert len(pred) == 1
    payload = pred[0]["payload"]
    assert payload["extensions"]["sentiment_assessment"] == {
        "direction": "short",
        "score": -0.2,
    }
    assert payload["extensions"]["event_shock"] == {
        "tier": "medium",
        "block_all_opens": False,
    }
