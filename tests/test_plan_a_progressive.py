from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer2_forecast.features import build_forecast_features
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.macro import MacroTimesFmModel
from sigforge.layer2_forecast.models.structural import StructuralForecastModel
from sigforge.layer2_forecast.news_features import extract_news_event_features


def _bars(n: int = 30, base: float = 100.0):
    return [
        OHLCVBar(timestamp=i, open=base + i, high=base + 1 + i, low=base - 1 + i, close=base + i, volume=10.0)
        for i in range(n)
    ]


@pytest.fixture
def base_snapshot():
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.0001,
        derivatives={"long_short_ratio": 1.05},
    )


def test_news_bearish_headline_produces_negative_signal(base_snapshot):
    base_snapshot.news = [
        NewsItem(title="Major exchange hack triggers liquidation crash", source="test"),
    ]
    feats = extract_news_event_features(base_snapshot)
    assert feats.headline_count >= 1
    assert feats.news_signal < 0


def test_build_forecast_features_includes_news_signal(base_snapshot):
    base_snapshot.news = [NewsItem(title="ETF approval rally surge breakout", source="test")]
    feats = build_forecast_features(base_snapshot)
    assert feats.news_signal > 0
    assert feats.feature_count >= 2


@pytest.mark.asyncio
async def test_structural_model_news_bearish_lowers_direction_prob():
    flat = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(n=30, base=100.0),
        funding_rate=0.0,
    )
    model = StructuralForecastModel()
    neutral = await model.predict(flat, horizon=6)
    flat.news = [
        NewsItem(title="Exchange hack crash ban liquidat", source="test"),
        NewsItem(title="SEC lawsuit regulatory ban outflow", source="test"),
    ]
    bearish = await model.predict(flat, horizon=6)
    assert bearish.direction_prob is not None
    assert neutral.direction_prob is not None
    assert bearish.direction_prob < neutral.direction_prob


@pytest.mark.asyncio
async def test_macro_model_uses_macro_snapshot(base_snapshot):
    base_snapshot.macro = {
        "market_cap_change_24h_pct": 3.5,
        "treasury_10y_yield_pct": 4.0,
        "dxy_index": 102.0,
    }
    model = MacroTimesFmModel()
    raw = await model.predict(base_snapshot, horizon=12)
    assert raw.model_id == "macro-timesfm"
    assert raw.direction_prob is not None
    assert raw.details.get("engine") in {"macro_heuristic", "timesfm"}


@pytest.mark.asyncio
async def test_engine_uses_model_weights_from_store(tmp_path, base_snapshot):
    store = ForecastStore(tmp_path / "w.db")
    store.record(
        trace_id="a",
        symbol="BTC/USDT",
        horizon=6,
        trend="up",
        forecast_return=0.01,
        confidence=0.7,
        price_at_forecast=100.0,
        models_used={"heuristic": "ok", "structural": "ok"},
    )
    store.mark_outcome(1, price_after=105.0, direction_correct=True, actual_return_pct=5.0, mae_pct=4.0)
    store.record(
        trace_id="b",
        symbol="BTC/USDT",
        horizon=6,
        trend="down",
        forecast_return=-0.02,
        confidence=0.8,
        price_at_forecast=100.0,
        models_used={"macro-timesfm": "ok"},
    )
    store.mark_outcome(2, price_after=98.0, direction_correct=True, actual_return_pct=-2.0, mae_pct=0.0)

    weights = store.model_weights()
    assert "heuristic" in weights
    assert weights["heuristic"] >= weights.get("macro-timesfm", 0)

    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    engine.register(StructuralForecastModel())
    engine.set_model_weights(weights)
    result = await engine.forecast(
        "BTC/USDT",
        base_snapshot,
        horizon=6,
        models=["heuristic", "structural"],
        publish=False,
    )
    assert result.model_health
