from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer1_data.quality import FieldStatus, assess_data_quality, ohlcv_source_tier_score


def _ohlcv_bar(i: int = 0) -> OHLCVBar:
    return OHLCVBar(
        timestamp=1_700_000_000_000 + i * 3_600_000,
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=10.0,
    )


def _full_snapshot(*, ohlcv_source: str = "binance_futures") -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        market_type="future",
        ohlcv=[_ohlcv_bar(i) for i in range(10)],
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        orderbook={"bids": [[100.0, 1.0]], "asks": [[100.5, 1.0]]},
        orderflow={"buy_volume": 100.0, "sell_volume": 90.0},
        fear_greed_index=55,
        news=[NewsItem(title="BTC update", source="reuters")],
        onchain={"active_addresses": 1_000_000},
        derivatives={"funding_oi": 1.0},
        defi={"tvl": 50_000_000_000},
        macro={"dxy": 104.0},
        metadata={
            "sources": {
                "ohlcv": {"source": ohlcv_source},
                "funding": {"source": "binance_futures"},
                "open_interest": {"source": "binance_futures"},
                "orderbook": {"source": "binance_futures"},
                "orderflow": {"source": "binance_futures"},
                "social": {"source": "alternative_me"},
                "news": {"source": "cryptopanic"},
                "onchain": {"source": "glassnode"},
                "derivatives": {"source": "coinglass"},
                "defi": {"source": "defillama"},
                "macro": {"source": "fred"},
            }
        },
    )


def test_all_available_core_near_100():
    report = assess_data_quality(_full_snapshot(ohlcv_source="binance_futures"))

    assert report.core_score >= 95
    assert report.context_score >= 90
    assert report.score == round(0.7 * report.core_score + 0.3 * report.context_score)
    assert report.ohlcv_source_tier_score == 100


def test_vision_fallback_sets_tier_45_and_lowers_core():
    report = assess_data_quality(_full_snapshot(ohlcv_source="binance_vision_spot_ohlcv"))

    assert report.ohlcv_source_tier_score == 45
    assert report.blocks["ohlcv"].status == FieldStatus.FALLBACK
    assert report.core_score < 90


def test_unknown_source_tier_is_20():
    assert ohlcv_source_tier_score("some_unknown_exchange") == 20


def test_okx_bybit_fallback_tier_before_generic_fallback():
    assert ohlcv_source_tier_score("okx_swap_fallback") == 75
    assert ohlcv_source_tier_score("bybit_linear_fallback") == 75
    assert ohlcv_source_tier_score("binance_futures_fallback") == 100
    assert ohlcv_source_tier_score("generic_exchange_fallback") == 45


def test_cached_vision_ohlcv_is_fallback():
    snapshot = _full_snapshot(ohlcv_source="binance_vision_spot_ohlcv")
    snapshot.metadata["sources"]["ohlcv"]["cache_hit"] = True

    report = assess_data_quality(snapshot)

    assert report.blocks["ohlcv"].status == FieldStatus.FALLBACK
    assert report.blocks["ohlcv"].detail == "cached_within_ttl"
    assert report.blocks["ohlcv"].source == "binance_vision_spot_ohlcv"
