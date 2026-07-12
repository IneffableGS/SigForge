from __future__ import annotations

from sigforge.core.config.settings import VolumePingSettings
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_factor.volume_ping import (
    alert_level_for_pings,
    compute_volume_ping,
    is_positive_ping,
    volume_ping_factors,
)


def _bar(
    *,
    volume: float = 100.0,
    taker_buy: float = 60.0,
    close: float = 1.0,
    quote_volume: float | None = None,
) -> OHLCVBar:
    return OHLCVBar(
        timestamp=1,
        open=close,
        high=close,
        low=close,
        close=close,
        volume=volume,
        quote_volume=quote_volume if quote_volume is not None else volume * close,
        taker_buy_volume=taker_buy,
    )


def test_positive_ping_by_vol_pct():
    bar = _bar(volume=100, taker_buy=80, close=10, quote_volume=1_000_000)
    assert is_positive_ping(bar, vol_24h_quote=200_000_000, btc_price=50_000, vol_pct_threshold=0.3)


def test_positive_ping_by_net_btc():
    bar = _bar(volume=100, taker_buy=95, close=50_000, quote_volume=5_000_000)
    assert is_positive_ping(bar, vol_24h_quote=1e12, btc_price=50_000, net_btc_threshold=10)


def test_no_ping_on_net_sell():
    bar = _bar(volume=100, taker_buy=30, close=10)
    assert not is_positive_ping(bar, vol_24h_quote=1e9, btc_price=50_000)


def test_compute_volume_ping_counts_and_factors():
    cfg = VolumePingSettings(bars_1m=10, ping_vol_pct_threshold=0.3, ping_net_btc_threshold=10)
    bars = [
        _bar(volume=100, taker_buy=80, close=10, quote_volume=800_000),
        _bar(volume=100, taker_buy=30, close=10, quote_volume=200_000),
        _bar(volume=100, taker_buy=85, close=10, quote_volume=900_000),
        _bar(volume=100, taker_buy=82, close=10, quote_volume=850_000),
        _bar(volume=100, taker_buy=40, close=10, quote_volume=300_000),
        _bar(volume=100, taker_buy=88, close=10, quote_volume=950_000),
        _bar(volume=100, taker_buy=35, close=10, quote_volume=250_000),
        _bar(volume=100, taker_buy=90, close=10, quote_volume=1_000_000),
        _bar(volume=100, taker_buy=50, close=10, quote_volume=400_000),
        _bar(volume=100, taker_buy=86, close=10, quote_volume=880_000),
    ]
    metrics = compute_volume_ping(bars, vol_24h_quote=200_000_000, btc_price=50_000, settings=cfg)
    assert metrics.ping_count >= 2
    assert metrics.net_vol_1h_pct != 0.0
    factors = volume_ping_factors(metrics)
    assert factors["volume_ping_1h"] >= 2.0
    assert "net_vol_1h_pct" in factors


def test_alert_level_yellow_and_red():
    cfg = VolumePingSettings(min_pings_yellow=3, min_pings_red=5)
    assert alert_level_for_pings(2, cfg) == "none"
    assert alert_level_for_pings(3, cfg) == "yellow"
    assert alert_level_for_pings(5, cfg) == "red"
