from __future__ import annotations

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.agents.analysts import SentimentAgent
from sigforge.intelligence.gemini_grounding import (
    NewsSearchError,
    build_news_query,
    search_symbol_news,
)


@pytest.mark.asyncio
async def test_research_merge_applies_news_weight():
    engine = ResearchEngine()
    engine.register(RuleBasedCognitionPlugin())
    engine.register(NewsDigestPlugin())
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        fear_greed_index=50,
        news=[NewsItem(title="Bitcoin ETF inflows hit record", source="test")],
        metadata={"news_intelligence": {"news_signal": 0.8, "headline_count": 1}},
    )
    research = await engine.research("BTC/USDT", snap, publish=False, use_rag=False)
    assert research.news_signal == pytest.approx(0.8)
    assert research.news_headline_count >= 1
    # Blended toward bullish news
    assert research.sentiment_score > 0


def test_sentiment_agent_surfaces_news_signal():
    research = Research(
        symbol="BTC/USDT",
        sentiment_score=0.1,
        confidence=0.5,
        market_summary="neutral",
        news_signal=0.7,
        news_headline_count=3,
    )
    report = SentimentAgent().analyze(research)
    assert report.metadata.get("news_signal") == 0.7
    assert any("news_signal" in e for e in report.evidence)


def test_build_news_query_includes_symbol():
    q = build_news_query("ETH/USDT")
    assert "ETH" in q
    assert "ETH/USDT" in q


@pytest.mark.asyncio
async def test_search_symbol_news_requires_api_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(NewsSearchError, match="GOOGLE_API_KEY"):
        await search_symbol_news("BTC/USDT")
