import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin


@pytest.mark.asyncio
async def test_rule_based_fear_greed_bearish():
    plugin = RuleBasedCognitionPlugin()
    snapshot = MarketSnapshot(symbol="BTC/USDT", fear_greed_index=80)
    result = await plugin.analyze(symbol="BTC/USDT", snapshot=snapshot, news=[])
    assert result.sentiment_score < 0
    assert "贪婪" in result.market_summary


@pytest.mark.asyncio
async def test_rule_based_includes_news_events():
    plugin = RuleBasedCognitionPlugin()
    snapshot = MarketSnapshot(symbol="BTC/USDT", fear_greed_index=50)
    news = [NewsItem(title="Regulation headline", source="rss")]
    result = await plugin.analyze(symbol="BTC/USDT", snapshot=snapshot, news=news)
    assert any("Regulation" in e.title for e in result.key_events)
