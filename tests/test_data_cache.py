from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.cache import MarketDataCache, cache_key
from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar


def test_cache_key_includes_kind_symbol_timeframe():
    query = DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1h", limit=50)
    assert cache_key(query) == "ohlcv:BTC/USDT:1h:50"


def test_market_data_cache_memory_hit(tmp_path):
    cache = MarketDataCache(db_path=tmp_path / "cache.db", ttl_sec=300)
    query = DataQuery(symbol="ETH/USDT", kind=DataKind.SOCIAL)
    cache.set(query, {"fear_greed_index": 42})
    assert cache.get(query) == {"fear_greed_index": 42}


def test_market_data_cache_persists_to_sqlite(tmp_path):
    db = tmp_path / "cache.db"
    query = DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING)
    cache1 = MarketDataCache(db_path=db, ttl_sec=300)
    cache1.set(query, {"funding_rate": 0.0002})

    cache2 = MarketDataCache(db_path=db, ttl_sec=300)
    assert cache2.get(query) == {"funding_rate": 0.0002}


def test_ohlcv_bar_model():
    bar = OHLCVBar(
        timestamp=1_700_000_000_000,
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=12.3,
    )
    assert bar.close == 100.5


def test_data_quality_cache_hit_within_ttl_scores_available():
    """Regression: TTL cache hits must not drop L1 score (watch prescreen + analyze)."""
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer1_data.quality import FieldStatus, assess_data_quality

    bars = [
        OHLCVBar(timestamp=i, open=100, high=101, low=99, close=100, volume=1.0)
        for i in range(20)
    ]
    cached_meta = {"cache_hit": True, "source": "cache"}
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        fear_greed_index=50,
        orderbook={"bids": [], "asks": []},
        orderflow={"buy_volume": 1.0, "sell_volume": 1.0},
        news=[],
        onchain={"status": "ok"},
        derivatives={"status": "ok"},
        defi={"status": "ok"},
        macro={"status": "ok"},
        metadata={
            "sources": {
                "ohlcv": cached_meta,
                "orderbook": cached_meta,
                "orderflow": cached_meta,
                "funding": {"source": "live"},
                "open_interest": {"source": "live"},
                "social": {"source": "fgi"},
                "news": cached_meta,
                "onchain": cached_meta,
                "derivatives": cached_meta,
                "defi": cached_meta,
                "macro": cached_meta,
            }
        },
    )
    report = assess_data_quality(snapshot)
    assert report.score >= 80
    assert report.blocks["orderbook"].status == FieldStatus.AVAILABLE
    assert "orderbook:stale" not in report.warnings
