import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.topics import make_topic, parse_topic


def test_make_topic_ohlcv_includes_timeframe_and_limit():
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="15m", limit=100)
    assert make_topic(q) == "crypto:ohlcv:BTC/USDT:15m:100"


def test_make_topic_funding_omits_unused_segments():
    q = DataQuery(symbol="ETH/USDT", kind=DataKind.FUNDING)
    assert make_topic(q) == "crypto:funding:ETH/USDT"


def test_make_topic_news_includes_limit():
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.NEWS, limit=10)
    assert make_topic(q) == "crypto:news:BTC/USDT:10"


def test_parse_topic_roundtrip_ohlcv():
    topic = "crypto:ohlcv:BTC/USDT:15m:100"
    parts = parse_topic(topic)
    assert parts["kind"] == DataKind.OHLCV
    assert parts["symbol"] == "BTC/USDT"
    assert parts["timeframe"] == "15m"
    assert parts["limit"] == 100


def test_parse_topic_invalid_raises():
    with pytest.raises(ValueError):
        parse_topic("bad")


def test_parse_topic_perp_symbol_with_settle_suffix():
    """ccxt swap symbols like BTC/USDT:USDT must not break limit/timeframe parsing."""
    topic = "crypto:ohlcv:BTC/USDT:USDT:1h:120"
    parts = parse_topic(topic)
    assert parts["kind"] == DataKind.OHLCV
    assert parts["symbol"] == "BTC/USDT:USDT"
    assert parts["timeframe"] == "1h"
    assert parts["limit"] == 120


def test_make_topic_roundtrip_perp_symbol():
    q = DataQuery(symbol="ETH/USDT:USDT", kind=DataKind.OHLCV, timeframe="1h", limit=80)
    topic = make_topic(q)
    parts = parse_topic(topic)
    assert parts["symbol"] == "ETH/USDT:USDT"
    assert parts["timeframe"] == "1h"
    assert parts["limit"] == 80
