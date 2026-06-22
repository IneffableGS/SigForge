import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel


def _snapshot_with_trend(up: bool = True) -> MarketSnapshot:
    bars = []
    price = 100.0
    for i in range(30):
        delta = 0.5 if up else -0.5
        price += delta
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.2,
                high=price + 0.5,
                low=price - 0.5,
                close=price,
                volume=10.0,
            )
        )
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars)


@pytest.mark.asyncio
async def test_heuristic_forecast_uptrend():
    model = HeuristicForecastModel()
    raw = await model.predict(_snapshot_with_trend(up=True), horizon=6)
    assert raw.trend == "up"
    assert raw.forecast_return > 0
    assert raw.confidence > 0


@pytest.mark.asyncio
async def test_heuristic_forecast_empty_ohlcv():
    model = HeuristicForecastModel()
    raw = await model.predict(MarketSnapshot(symbol="BTC/USDT"), horizon=6)
    assert raw.confidence == 0.0
    assert raw.trend == "flat"
