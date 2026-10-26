"""D3: the derivative-history cache is used only when it reaches the bars it describes."""

import asyncio

from sigforge.layer1_data.feature_store import FeatureStore
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.derivative_history import _load_series, required_end_ms

H = 3_600_000
NOW = 1_792_900_000_000


def _bars(end_ms: int, n: int = 30) -> list[OHLCVBar]:
    return [OHLCVBar(timestamp=end_ms - (n - 1 - i) * H, open=1, high=1, low=1, close=1, volume=1) for i in range(n)]


def _run(store, bars, series_type="funding"):
    calls = []

    async def fetch():
        calls.append(1)
        return [(NOW - i * 8 * H, 0.0001) for i in range(30)][::-1], "binance"

    out = asyncio.run(_load_series(store, "BTC/USDT", series_type, fetch, limit=30,
                                   required_end=required_end_ms(bars, series_type)))
    return out, calls


def test_a_stale_cache_is_refetched_and_refreshed(tmp_path):
    store = FeatureStore(tmp_path / "derivatives.db")
    store.put_series("BTC/USDT", "funding", [(NOW - 120 * 24 * H - i * 8 * H, 0.0002) for i in range(30)])
    (series, source), calls = _run(store, _bars(NOW))
    assert source == "binance" and calls == [1]
    assert store.get_series("BTC/USDT", "funding")[-1][0] == NOW  # cache refreshed


def test_a_fresh_cache_is_used(tmp_path):
    store = FeatureStore(tmp_path / "derivatives.db")
    store.put_series("BTC/USDT", "funding", [(NOW - 2 * H - i * 8 * H, 0.0002) for i in range(30)])
    (series, source), calls = _run(store, _bars(NOW))
    assert source == "cache" and calls == []


def test_required_end_follows_the_series_period():
    bars = _bars(NOW)
    assert required_end_ms(bars, "funding") == NOW - 9 * H
    assert required_end_ms(bars, "open_interest:1h") == NOW - 2 * H
    assert required_end_ms(bars, "open_interest:5m") == NOW - 600_000
    assert required_end_ms([], "funding") is None
