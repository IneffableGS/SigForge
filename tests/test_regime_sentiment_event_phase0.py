"""Phase 0: RegimeAssessmentV3 / SentimentAssessment / EventShockVerdict
contract dual-write + parity (zero behavior change).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.event_shock import (
    EventShockConfig,
    evaluate_event_shock,
)
from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2
from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3
from sigforge.layer2_forecast.sentiment import assess_sentiment


def _bars(closes, *, spread=0.001):
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=float(c),
            high=float(c) * (1 + spread),
            low=float(c) * (1 - spread),
            close=float(c),
            volume=10.0,
        )
        for i, c in enumerate(closes)
    ]


def _ranging_bars():
    return _bars([100.0 + (i % 3) * 0.1 for i in range(40)])


def _trending_bars():
    return _bars([100.0 + i * 0.5 for i in range(40)])


def _high_vol_bars():
    return _bars([90.0 if i % 2 == 0 else 110.0 for i in range(40)], spread=0.03)


def _news_intel(urgency=0.1, engine="keyword", signal=0.0, available=True, count=3):
    return {
        "urgency": urgency,
        "engine": engine,
        "news_signal": signal,
        "headline_count": count,
        "news_available": available,
    }


def _news_items(now=True):
    ts = datetime.now(timezone.utc) if now else None
    return [
        NewsItem(
            title=f"event-{i}",
            url=f"https://example.com/{i}",
            published_at=ts,
            source="test",
        )
        for i in range(3)
    ]


def _snapshot(bars=None, *, fgi=None, news=None, meta=None):
    return MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=_ranging_bars() if bars is None else bars,
        fear_greed_index=fgi,
        news=news or [],
        metadata=dict(meta or {}),
    )


# ------------------------------------------------------------ state parity


@pytest.mark.parametrize(
    "bars",
    [_ranging_bars(), _trending_bars(), _high_vol_bars()],
)
def test_state_regime_parity_with_legacy_bars_only(bars) -> None:
    """No fg/news -> V3 state-only dominant == legacy V2 dominant."""
    snap = _snapshot(bars)
    legacy = RegimeEngineV2().assess(snap)
    state = RegimeEngineV3().assess(snap)
    assert state.dominant == legacy.dominant_regime
    assert set(state.classes) == {"trending", "ranging", "high_volatility"}
    assert "event_risk" not in state.classes
    assert "news" not in state.sources and "fear_greed" not in state.sources


def test_state_regime_defaults_to_ranging_on_empty_bars() -> None:
    state = RegimeEngineV3().assess(_snapshot([]))
    assert state.dominant == "ranging"
    assert state.classes["ranging"] == 1.0


# ------------------------------------------------------------ sentiment


def test_sentiment_neutral_when_unavailable() -> None:
    snap = _snapshot()
    s = assess_sentiment(snap)
    assert s.available is False
    assert s.direction == "neutral"
    assert s.score == 0.0


def test_sentiment_direction_from_news_signal_and_fgi() -> None:
    snap = _snapshot(fgi=30, meta={"news_intelligence": _news_intel(signal=-0.3)})
    s = assess_sentiment(snap)
    assert s.available is True
    assert s.direction == "short"
    assert s.score < 0.0
    assert s.magnitude == pytest.approx(abs(s.score), abs=1e-6)


def test_sentiment_long_when_positive() -> None:
    snap = _snapshot(fgi=70, meta={"news_intelligence": _news_intel(signal=0.4)})
    s = assess_sentiment(snap)
    assert s.direction == "long"


# ------------------------------------------------------------ event shock


def test_event_shock_none_for_ordinary_news() -> None:
    snap = _snapshot(
        news=_news_items(),
        meta={"news_intelligence": _news_intel(urgency=0.1, engine="keyword", signal=0.0)},
    )
    v = evaluate_event_shock(snap, config=EventShockConfig())
    assert v.tier == "none"
    assert v.block_all_opens is False
    assert v.blocked_directions == frozenset()


def test_event_shock_medium_keyword_only_at_cap() -> None:
    snap = _snapshot(
        news=_news_items(),
        meta={"news_intelligence": _news_intel(urgency=0.5, engine="keyword", signal=0.2)},
    )
    v = evaluate_event_shock(snap, config=EventShockConfig())
    assert v.tier == "medium"
    assert v.size_mult == pytest.approx(0.5)
    assert v.confidence_cap == pytest.approx(0.6)


def test_event_shock_major_directional_llm() -> None:
    snap = _snapshot(
        bars=_high_vol_bars(),
        news=_news_items(),
        meta={"news_intelligence": _news_intel(urgency=0.9, engine="llm", signal=-0.5)},
    )
    v = evaluate_event_shock(snap, config=EventShockConfig())
    assert v.tier == "major"
    assert v.blocked_directions == frozenset({"long"})  # bearish -> block long
    assert v.block_all_opens is False
    assert v.size_mult == pytest.approx(0.75)


def test_event_shock_major_unknown_direction_blocks_all() -> None:
    snap = _snapshot(
        bars=_high_vol_bars(),
        news=_news_items(),
        meta={"news_intelligence": _news_intel(urgency=0.9, engine="llm", signal=0.0)},
    )
    v = evaluate_event_shock(snap, config=EventShockConfig())
    assert v.tier == "major"
    assert v.direction == "unknown"
    assert v.block_all_opens is True


def test_event_shock_fail_closed_live_when_news_missing() -> None:
    snap = _snapshot()
    v = evaluate_event_shock(snap, config=EventShockConfig(), live=True)
    assert v.tier == "major"
    assert v.block_all_opens is True
    assert v.reason == "missing_evidence"
    assert v.source_available is False


def test_event_shock_paper_degrades_when_news_missing() -> None:
    snap = _snapshot()
    v = evaluate_event_shock(snap, config=EventShockConfig(), live=False)
    assert v.tier == "none"
    assert v.source_available is False
    assert v.block_all_opens is False
