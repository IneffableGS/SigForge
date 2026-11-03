"""Test /api/data-layers bridge endpoint returns the data-to-execution layers snapshot subset."""

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.frontend_bridge import router
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar


@pytest.fixture
def client(monkeypatch):
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=[OHLCVBar(timestamp=1, open=1, high=2, low=0.5, close=1.5, volume=10)],
        funding_rate=0.0001,
        open_interest=999.0,
        orderflow={"whale_trade_count": 1, "whale_imbalance": 0.5, "source": "binance"},
        news=[NewsItem(title="ETF approved", impact_hint="high")],
        fear_greed_index=61,
    )

    class _Hub:
        async def get_snapshot(self, query, **kwargs):
            return snap

    app = FastAPI()
    app.include_router(router)
    app.state.sf = type("SF", (), {"hub": _Hub()})()
    return TestClient(app)


def test_data_layers_returns_all_layers(client):
    res = client.get("/api/data-layers?symbol=BTC%2FUSDT")
    assert res.status_code == 200
    payload = res.json()
    assert payload["available"] is True
    assert payload["bar_count"] == 1
    assert payload["ohlcv_tail"][0]["close"] == 1.5
    assert payload["funding_rate"] == 0.0001
    assert payload["open_interest"] == 999.0
    assert payload["orderflow"]["whale_trade_count"] == 1
    assert payload["news"][0]["title"] == "ETF approved"


def test_data_layers_unavailable_on_hub_failure(client):
    class _BrokenHub:
        async def get_snapshot(self, query, **kwargs):
            raise RuntimeError("venue down")

    client.app.state.sf.hub = _BrokenHub()
    res = client.get("/api/data-layers")
    assert res.status_code == 200
    assert res.json()["available"] is False
