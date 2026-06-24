from __future__ import annotations

import pytest

from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind, MarketSnapshot, OHLCVBar
from sigforge.layer1_data.snapshot_guard import (
    InsufficientMarketDataError,
    fetch_tradeable_snapshot,
    require_tradeable_snapshot,
    resolve_min_ohlcv_bars,
)
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.registry import register_binance_futures_sources


def _snapshot(bars: int) -> MarketSnapshot:
    ohlcv = [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
        )
        for i in range(bars)
    ]
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        market_type="future",
        ohlcv=ohlcv,
        metadata={"sources": {"ohlcv": {"fallback_errors": [{"source": "x", "error": "451"}]}}},
    )


def test_require_tradeable_snapshot_ok():
    require_tradeable_snapshot(_snapshot(12), min_bars=10)


def test_require_tradeable_snapshot_raises():
    with pytest.raises(InsufficientMarketDataError) as exc:
        require_tradeable_snapshot(_snapshot(0), min_bars=10)
    assert exc.value.ohlcv_bars == 0
    assert exc.value.min_bars == 10
    assert "451" in str(exc.value) or "source_errors" in str(exc.value)
    assert "地区限制" in str(exc.value)


def test_mainnet_futures_ohlcv_has_fallback_chain():
    hub = MarketDataHub()
    register_binance_futures_sources(hub, SigForgeSettings())
    source = hub._sources[DataKind.OHLCV]  # noqa: SLF001
    assert isinstance(source, FallbackDataSource)
    assert len(source._sources) >= 5  # noqa: SLF001
    assert source._sources[0].source_id == "binance_vision_spot_ohlcv"  # noqa: SLF001


@pytest.mark.asyncio
async def test_analyze_service_rejects_empty_ohlcv(tmp_path):
    from sigforge.application.factory import AnalyzeService, build_paper_app
    from sigforge.layer1_data.models import SnapshotQuery

    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    app.hub._sources.clear()  # noqa: SLF001
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    from sigforge.layer1_data.sources.social import StaticSocialSource

    app.hub.register(StaticOHLCVSource([]))
    app.hub.register(StaticSocialSource(fear_greed_index=50))

    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h", ohlcv_limit=20),
        publish=False,
    )
    assert snapshot.ohlcv == []

    with pytest.raises(InsufficientMarketDataError):
        await AnalyzeService(app).analyze("BTC/USDT")


@pytest.mark.asyncio
async def test_hub_get_snapshot_require_min_bars():
    hub = MarketDataHub()
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource

    hub.register(StaticOHLCVSource([]))
    from sigforge.layer1_data.models import SnapshotQuery

    snap = await hub.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h", ohlcv_limit=20),
        publish=False,
    )
    assert snap.ohlcv == []

    with pytest.raises(InsufficientMarketDataError):
        await hub.get_snapshot(
            SnapshotQuery(symbol="BTC/USDT", timeframe="1h", ohlcv_limit=20),
            publish=False,
            require_min_bars=10,
        )


@pytest.mark.asyncio
async def test_fetch_tradeable_snapshot(tmp_path):
    from sigforge.application.factory import build_paper_app
    from sigforge.layer1_data.models import SnapshotQuery

    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    snapshot = await fetch_tradeable_snapshot(
        app.hub,
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h", ohlcv_limit=20),
        settings=app.settings,
        publish=False,
    )
    assert len(snapshot.ohlcv) >= resolve_min_ohlcv_bars(app.settings)


@pytest.mark.asyncio
async def test_brief_skips_failed_symbol(tmp_path):
    from sigforge.application.brief_service import BriefService
    from sigforge.application.factory import build_paper_app
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    from sigforge.layer1_data.sources.social import StaticSocialSource

    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    text, ok = await BriefService(app).brief_with_stats(["BTC/USDT"])
    assert ok == 1
    assert "BTC/USDT" in text

    empty_app = build_paper_app(data_dir=tmp_path / "empty", with_execution=False, static_data=True)
    empty_app.hub._sources.clear()  # noqa: SLF001
    empty_app.hub.register(StaticOHLCVSource([]))
    empty_app.hub.register(StaticSocialSource(fear_greed_index=50))
    text, ok = await BriefService(empty_app).brief_with_stats(["BTC/USDT", "ETH/USDT"])
    assert ok == 0
    assert "数据不可用" in text
    assert "BTC/USDT" in text
    assert "ETH/USDT" in text


@pytest.mark.asyncio
async def test_probe_mainnet_market_data_empty(tmp_path, monkeypatch):
    from sigforge.application.connectivity import probe_mainnet_market_data
    from sigforge.application.factory import build_paper_app

    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    app.hub._sources.clear()  # noqa: SLF001
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    from sigforge.layer1_data.sources.social import StaticSocialSource

    app.hub.register(StaticOHLCVSource([]))
    app.hub.register(StaticSocialSource(fear_greed_index=50))

    def fake_build_app(mode, **kwargs):
        del mode, kwargs
        return app

    monkeypatch.setattr("sigforge.application.factory.build_app", fake_build_app)
    report = await probe_mainnet_market_data(symbol="BTC/USDT")
    assert report["ok"] is False
    assert report["ohlcv_bars"] == 0
    assert report["min_bars"] >= 1
