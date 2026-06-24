from __future__ import annotations

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.public_binance import (
    SPOT_VISION_BASE,
    PublicBinanceVisionOHLCVSource,
)


@pytest.mark.asyncio
async def test_vision_ohlcv_uses_data_api_base(monkeypatch):
    seen: list[str] = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [
                [1_700_000_000_000, "42000", "42500", "41800", "42300", "100"],
            ]

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, params=None):
            seen.append(url)
            return FakeResponse()

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.public_binance.httpx.AsyncClient",
        FakeClient,
    )

    rows = await PublicBinanceVisionOHLCVSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1h", limit=5),
    )
    assert len(rows) == 1
    assert rows[0]["close"] == 42300.0
    assert seen == [f"{SPOT_VISION_BASE}/api/v3/klines"]
