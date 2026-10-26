"""D5: forecasts are scored at the bar that closes when their horizon ends."""

from types import SimpleNamespace

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer7_evolution.forecast_outcome import close_at_maturity, maturity_ms

H = 3_600_000
T0 = 1_792_800_000_000  # an hour boundary


def _bars(start_ms: int, n: int) -> list[OHLCVBar]:
    return [OHLCVBar(timestamp=start_ms + i * H, open=100 + i, high=101 + i, low=99 + i, close=100.5 + i, volume=1)
            for i in range(n)]


def test_maturity_is_created_at_plus_horizon_bars():
    rec = SimpleNamespace(created_at="2026-10-25T21:00:16+00:00", horizon=12)
    assert maturity_ms(rec, H) == 1_792_962_016_000 + 12 * H
    assert maturity_ms(SimpleNamespace(created_at=None, horizon=12), H) is None


def test_close_at_maturity_uses_the_bar_that_closed_then_not_the_latest():
    bars = _bars(T0, 48)
    due = T0 + 12 * H + 16_000  # 12 h after a forecast made 16 s past T0
    assert close_at_maturity(bars, due, H) == bars[11].close  # bar [T0+11h, T0+12h)
    assert close_at_maturity(bars, due, H) != bars[-1].close
    assert close_at_maturity(_bars(T0 + 30 * H, 10), due, H) is None  # window starts after maturity
    assert close_at_maturity(_bars(T0 - 40 * H, 10), due, H) is None  # window ends long before


def test_store_records_and_returns_the_timeframe(tmp_path):
    store = ForecastStore(tmp_path / "f.db")
    store.record(trace_id="t1", symbol="BTC/USDT", horizon=12, trend="up", forecast_return=0.01,
                 confidence=0.6, price_at_forecast=100.0, timeframe="1h")
    store.record(trace_id="t0", symbol="BTC/USDT", horizon=6, trend="up", forecast_return=0.01,
                 confidence=0.6, price_at_forecast=100.0)
    by_id = {r.trace_id: r for r in store.pending()}
    assert by_id["t1"].timeframe == "1h" and by_id["t1"].horizon == 12 and by_id["t1"].created_at
    assert by_id["t0"].timeframe is None  # legacy record: never scored
    ForecastStore(tmp_path / "f.db")  # reopening keeps the migrated column
