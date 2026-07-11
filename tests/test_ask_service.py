from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from sigforge.application.ask_service import AskService, _guess_symbol
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar


def test_guess_symbol_from_query():
    assert _guess_symbol("BTC funding 怎样", None) == "BTC/USDT"
    assert _guess_symbol("看下 eth/usdt", None) == "ETH/USDT"
    assert _guess_symbol("hello", "SOL/USDT") == "SOL/USDT"


@pytest.mark.asyncio
async def test_ask_never_needs_execution():
    hub = MagicMock()
    hub.get_snapshot = AsyncMock(
        return_value=MarketSnapshot(
            symbol="BTC/USDT",
            funding_rate=0.0001,
            fear_greed_index=45,
            ohlcv=[
                OHLCVBar(timestamp=1, open=1, high=1, low=1, close=100.0, volume=1),
                OHLCVBar(timestamp=2, open=1, high=1, low=1, close=101.0, volume=1),
            ],
            news=[NewsItem(title="BTC holds support", source="t")],
        )
    )
    settings = MagicMock()
    settings.ask.max_context_chars = 4000
    settings.ask.enable_llm = False
    settings.default_timeframe = "1h"
    settings.ohlcv_limit = 100
    app = MagicMock()
    app.hub = hub
    app.settings = settings
    app.pipeline = None
    result = await AskService(app).ask("BTC funding 怎样")
    assert result.symbol == "BTC/USDT"
    assert "轻量摘要" in result.answer
    assert "funding" in result.answer.lower() or "0.01%" in result.answer or "funding" in result.answer
    hub.get_snapshot.assert_awaited()
