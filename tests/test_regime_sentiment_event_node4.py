"""Node 4: ledger contracts, event_shock ledger, Alpha migration."""

from __future__ import annotations

from decimal import Decimal

from sigforge.application.adapters.forecast_to_prediction import to_prediction
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    validate_draft_contract,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.persistence.event_shock_ledger import EventShockLedger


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


def test_to_prediction_carries_sentiment_and_event_shock() -> None:
    p = to_prediction(
        _forecast(),
        regime="ranging",
        sentiment={"direction": "short", "score": -0.3},
        event_shock={"tier": "medium", "block_all_opens": False},
    )
    assert p.extensions["sentiment_assessment"] == {"direction": "short", "score": -0.3}
    assert p.extensions["event_shock"] == {"tier": "medium", "block_all_opens": False}


def test_event_shock_ledger_roundtrip(tmp_path) -> None:
    ledger = EventShockLedger(tmp_path / "event_shock.db")
    ledger.record(
        trace_id="t1",
        symbol="SOL/USDT",
        verdict={
            "version": "event_shock_v1",
            "tier": "major",
            "evidence": ["https://example.com/1"],
        },
        ts="2026-08-14T00:00:00Z",
    )
    rec = ledger.read("t1")
    assert rec is not None
    assert rec["tier"] == "major"
    assert rec["evidence"] == ["https://example.com/1"]
    assert rec["_ledger_symbol"] == "SOL/USDT"
    latest = ledger.latest("SOL/USDT")
    assert len(latest) == 1
    assert latest[0]["_ledger_trace_id"] == "t1"


def test_draft_rejects_event_risk_regime() -> None:
    draft = DraftHypothesis(
        draft_id="d1",
        source="signal:test",
        source_type="signal",
        expected_direction="short",
        effective_regime="event_risk",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="ic",
    )
    verdict = validate_draft_contract(draft)
    assert "effective_regime" in verdict.failed


def test_draft_accepts_state_regimes() -> None:
    for regime in ("trending", "ranging", "high_volatility", "all"):
        draft = DraftHypothesis(
            draft_id=f"d-{regime}",
            source="signal:test",
            source_type="signal",
            expected_direction="long",
            effective_regime=regime,
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="ic",
        )
        verdict = validate_draft_contract(draft)
        assert "effective_regime" not in verdict.failed


def test_registry_has_no_event_risk_hypothesis() -> None:
    registry = HypothesisRegistry()
    assert all(h.effective_regime != "event_risk" for h in registry._hypotheses.values())
    # by_regime wildcard: only "all"-domain hypotheses may match a stale query.
    assert all(h.effective_regime == "all" for h in registry.by_regime("event_risk"))
