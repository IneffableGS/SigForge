"""P1-B - event_risk must reflect severity, not headline count."""

from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.intelligence.news_features import extract_news_event_features
from sigforge.layer2_forecast.event_shock import EventShockConfig, evaluate_event_shock


def _news(
    titles: list[str],
    *,
    impact_hint: str = "",
    regulatory_tag: str = "",
) -> list[NewsItem]:
    return [
        NewsItem(
            title=t,
            url=f"u{i}",
            source="rss",
            impact_hint=impact_hint,
            regulatory_tag=regulatory_tag,
        )
        for i, t in enumerate(titles)
    ]


def _snapshot(news: list[NewsItem] | None, metadata: dict | None = None) -> MarketSnapshot:
    bars = [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0 + i * 0.1,
            high=100.0 + i * 0.1 + 1.0,
            low=100.0 + i * 0.1 - 1.0,
            close=100.0 + i * 0.1,
            volume=10.0,
        )
        for i in range(30)
    ]
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        news=news or [],
        fear_greed_index=29,
        metadata=metadata or {},
    )


def _event_tier(news: list[NewsItem] | None, metadata: dict | None = None) -> str:
    """Production event-risk path: NewsIntelligence -> EventShockVerdict tier (live)."""
    snap = _snapshot(news, metadata)
    from sigforge.intelligence.news_intelligence import NewsIntelligence
    import asyncio

    result = asyncio.run(NewsIntelligence(llm_enabled=False).enrich(snap))
    snap.metadata["news_intelligence"]["news_available"] = result.news_available
    return evaluate_event_shock(snap, config=EventShockConfig(), live=True).tier


def test_ordinary_news_does_not_trigger_event_risk() -> None:
    """D: 10 ordinary headlines must NOT produce urgency=1 or event_risk."""
    items = _news([f"ordinary headline {i}" for i in range(10)])
    feats = extract_news_event_features(_snapshot(items))
    assert feats.headline_count == 10
    assert feats.urgency < 0.5
    assert _event_tier(items) == "none"


def test_few_high_severity_keywords_trigger_event_risk() -> None:
    """E: a few crash/hack headlines must trigger event risk."""
    items = _news(["Bitcoin crash", "exchange hack liquidations"])
    feats = extract_news_event_features(_snapshot(items))
    assert feats.urgency >= 0.8
    assert _event_tier(items) != "none"


def test_impact_hint_high_triggers_event_risk() -> None:
    """E2: single high-impact regulatory item triggers event risk."""
    items = _news(
        ["SEC lawsuit against major exchange"],
        impact_hint="high",
        regulatory_tag="sec",
    )
    feats = extract_news_event_features(_snapshot(items))
    assert feats.urgency >= 0.9
    assert _event_tier(items) != "none"


def test_duplicate_headlines_deduplicated() -> None:
    """Same story from multiple feeds must be counted once."""
    items = _news(["Bitcoin crash", "Bitcoin crash", "Bitcoin crash", "market update"])
    feats = extract_news_event_features(_snapshot(items))
    assert feats.headline_count == 2


def test_news_unavailable_fails_closed() -> None:
    """F: missing news must not silently clear event risk (fail-closed)."""
    assert _event_tier([]) != "none"


def test_llm_urgency_is_consumed() -> None:
    """LLM urgency must participate even with ordinary headlines."""
    items = _news([f"ordinary headline {i}" for i in range(6)])
    feats = extract_news_event_features(
        _snapshot(items, metadata={"llm_news_urgency": 0.9})
    )
    assert feats.urgency >= 0.8
    assert _event_tier(items, metadata={"llm_news_urgency": 0.9}) != "none"


def test_newsitem_severity_fields_preserved() -> None:
    item = NewsItem(
        title="SEC action",
        url="u",
        source="rss",
        impact_hint="high",
        regulatory_tag="sec",
    )
    assert item.impact_hint == "high"
    assert item.regulatory_tag == "sec"
