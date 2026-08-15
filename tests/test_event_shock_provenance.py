"""F3: EventShock derivation provenance -- the ledger must allow rebuilding
effective_severity / market_impact from persisted inputs (not recomputation)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.event_shock import (
    EventShockConfig,
    evaluate_event_shock,
)
from sigforge.persistence.event_shock_ledger import EventShockLedger


def _bars(n: int = 30):
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=100.0 + i * 0.01,
            high=100.2 + i * 0.01,
            low=99.8 + i * 0.01,
            close=100.1 + i * 0.01,
            volume=10.0,
        )
        for i in range(n)
    ]


def _news(age_hours: float):
    ts = datetime.now(timezone.utc) - timedelta(hours=age_hours)
    return [
        NewsItem(
            title=f"event-{i}",
            url=f"https://example.com/{i}",
            published_at=ts,
            source="test",
        )
        for i in range(3)
    ]


def _snapshot(age_hours: float = 2.0):
    return MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=_bars(),
        news=_news(age_hours),
        metadata={
            "news_intelligence": {
                "urgency": 0.5,
                "engine": "keyword",
                "news_signal": 0.2,
                "headline_count": 3,
                "news_available": True,
            }
        },
    )


def test_verdict_carries_derivation_provenance() -> None:
    v = evaluate_event_shock(_snapshot(), config=EventShockConfig())
    assert v.formula_version == "event_shock_v1.0"
    assert v.volatility is not None
    assert v.reference_price is not None
    assert v.impact_proxy is not None
    assert 0 < v.decay_factor <= 1
    assert v.novelty_factor == 1.0
    assert v.age_hours == pytest.approx(2.0, abs=0.05)
    assert v.decay_half_life_h == 12.0  # global_macro default
    # Rebuild the derived values from persisted inputs.
    assert v.effective_severity == pytest.approx(
        v.severity * v.decay_factor * v.novelty_factor, abs=1e-6
    )
    assert v.market_impact == pytest.approx(v.severity * v.impact_proxy, abs=1e-6)


def test_ledger_rebuilds_derivation_from_stored_inputs(tmp_path) -> None:
    ledger = EventShockLedger(tmp_path / "es.db")
    v = evaluate_event_shock(_snapshot(), config=EventShockConfig())
    ledger.record(
        trace_id="t1",
        symbol="SOL/USDT",
        verdict=v.to_dict(),
        ts="2026-08-15T00:00:00Z",
    )
    rec = ledger.read("t1")
    assert rec is not None
    assert rec["volatility"] == v.volatility
    assert rec["reference_price"] == v.reference_price
    assert rec["impact_proxy"] == v.impact_proxy
    assert rec["decay_factor"] == v.decay_factor
    assert rec["novelty_factor"] == v.novelty_factor
    assert rec["formula_version"] == v.formula_version
    rebuilt_eff = rec["severity"] * rec["decay_factor"] * rec["novelty_factor"]
    assert rebuilt_eff == pytest.approx(rec["effective_severity"], abs=1e-6)
    rebuilt_impact = rec["severity"] * rec["impact_proxy"]
    assert rebuilt_impact == pytest.approx(rec["market_impact"], abs=1e-6)
