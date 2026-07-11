from __future__ import annotations

import pytest

from sigforge.layer3_research.plugin_registry import (
    ConflictingResearchPluginsError,
    UnknownResearchPluginError,
    create_cognition_plugin,
    register_research_plugins,
    validate_research_plugin_ids,
)
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin


def test_validate_default_hybrid():
    validate_research_plugin_ids(["hybrid"])


def test_validate_rejects_hybrid_with_child():
    with pytest.raises(ConflictingResearchPluginsError):
        validate_research_plugin_ids(["hybrid", "crypto_sentiment"])


def test_validate_unknown():
    with pytest.raises(UnknownResearchPluginError):
        validate_research_plugin_ids(["not_a_plugin"])


def test_create_and_register_hybrid():
    engine = ResearchEngine()
    ids = register_research_plugins(engine, ["hybrid"])
    assert ids == ["hybrid"]
    assert "hybrid" in engine._plugins


@pytest.mark.asyncio
async def test_news_digest_plugin():
    plugin = NewsDigestPlugin()
    assert plugin.plugin_id == "news_digest"
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        news=[NewsItem(title="Bitcoin ETF inflows surge", source="test")],
    )
    partial = await plugin.analyze("BTC/USDT", snap, snap.news)
    assert partial.plugin_id == "news_digest"
    assert partial.key_events
    assert "news_digest" in partial.market_summary


def test_create_news_digest():
    p = create_cognition_plugin("news_digest")
    assert p.plugin_id == "news_digest"
