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
