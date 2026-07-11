import json
import pytest

from sigforge.application.factory import build_app
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_factor.daily import (
    load_onchain_daily_cache,
    onchain_cache_path,
    run_daily_batch,
    save_onchain_daily_cache,
)
from sigforge.layer2_factor.store import FactorPanelStore


def _bars(n: int = 30) -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0 + i * 0.01,
            volume=1000.0,
        )
        for i in range(n)
    ]


@pytest.mark.asyncio
async def test_run_daily_batch_writes_daily_tier(tmp_path, monkeypatch):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")

    async def fake_snapshot(query, *, publish=True, require_min_bars=None):
        _ = (publish, require_min_bars)
        news = []
        if query.symbol == "BTC/USDT":
            news = [NewsItem(title="BTC rally continues", source="test")]
        return MarketSnapshot(
            symbol=query.symbol,
            timeframe=query.timeframe,
            ohlcv=_bars(),
            news=news,
            onchain={"active_addresses": 900_000, "exchange_netflow_proxy": 0.1},
        )

    monkeypatch.setattr(sf.hub, "get_snapshot", fake_snapshot)

    panel = await run_daily_batch(
        sf,
        store,
        ["BTC/USDT", "ETH/USDT"],
        ts="2026-06-25T12:00:00+00:00",
        exchange="binance",
        timeframe="1h",
        workers=2,
    )
    assert "BTC/USDT" in panel
    assert onchain_cache_path(sf).exists()
    cached = load_onchain_daily_cache(sf)
    assert "BTC/USDT" in cached


def test_onchain_cache_roundtrip(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    save_onchain_daily_cache(sf, {"ETH/USDT": {"active_addresses_proxy": 0.42}})
    loaded = load_onchain_daily_cache(sf)
    assert loaded["ETH/USDT"]["active_addresses_proxy"] == pytest.approx(0.42)
    raw = json.loads(onchain_cache_path(sf).read_text(encoding="utf-8"))
    assert "cached_at" in raw
