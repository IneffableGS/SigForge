from __future__ import annotations

import math

from sigforge.layer2_forecast.regime_engine_v2 import (
    REGIME_CLASSES,
    RegimeAssessment,
    RegimeEngineV2,
)


def _snap(bars, *, fear_greed=50, urgency=None, news_available=None):
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar

    meta = {}
    if urgency is not None:
        meta["news_intelligence"] = {
            "urgency": urgency,
            "news_available": True,
        }
    elif news_available:
        meta["news_intelligence"] = {"urgency": 0.0, "news_available": True}
    ohlcv = [OHLCVBar(**b) for b in bars]
    return MarketSnapshot(
        symbol="BTC/USDT", ohlcv=ohlcv, fear_greed_index=fear_greed, metadata=meta
    )


def _flat_bars(n=60, price=100.0):
    return [
        {"timestamp": i, "open": price, "high": price, "low": price,
         "close": price, "volume": 1.0}
        for i in range(n)
    ]


def test_classes_are_four():
    assert REGIME_CLASSES == (
        "trending", "ranging", "high_volatility", "event_risk",
    )


def test_distribution_sums_to_one_and_confidence_is_max():
    eng = RegimeEngineV2()
    a = eng.assess(_snap(_flat_bars()))
    assert isinstance(a, RegimeAssessment)
    assert math.isclose(sum(a.regime_probability.values()), 1.0, abs_tol=1e-9)
    assert math.isclose(a.confidence, max(a.regime_probability.values()), abs_tol=1e-9)
    assert a.dominant_regime in REGIME_CLASSES


def test_no_ohlcv_falls_back_to_ranging():
    eng = RegimeEngineV2()
    from sigforge.layer1_data.models import MarketSnapshot

    a = eng.assess(MarketSnapshot(symbol="BTC/USDT", ohlcv=[]))
    assert a.dominant_regime == "ranging"
    assert a.regime_probability["ranging"] == 1.0
    assert a.confidence == 1.0

def _trend_bars(n=60, start=100.0, step=1.0):
    bars = []
    price = start
    for i in range(n):
        bars.append({"timestamp": i, "open": price, "high": price,
                     "low": price, "close": price, "volume": 1.0})
        price += step
    return bars


def _volatile_bars(n=60, price=100.0, rng=8.0):
    bars = []
    for i in range(n):
        hi = price + rng
        lo = price - rng
        bars.append({"timestamp": i, "open": price, "high": hi,
                     "low": lo, "close": price, "volume": 1.0})
    return bars


def test_strong_trend_is_trending():
    a = RegimeEngineV2().assess(_snap(_trend_bars(step=2.0)))
    assert a.dominant_regime == "trending"


def test_high_range_is_high_volatility():
    a = RegimeEngineV2().assess(_snap(_volatile_bars(rng=10.0)))
    assert a.dominant_regime == "high_volatility"


def test_extreme_sentiment_is_event_risk():
    a = RegimeEngineV2().assess(_snap(_flat_bars(), fear_greed=90))
    assert a.dominant_regime == "event_risk"


def test_high_news_urgency_is_event_risk():
    a = RegimeEngineV2().assess(_snap(_flat_bars(), urgency=0.9))
    assert a.dominant_regime == "event_risk"


def test_calm_flat_is_ranging():
    # Offline bars-only labeling (no news_intelligence attached) keeps the
    # legacy market-structure semantics.
    a = RegimeEngineV2().assess(_snap(_flat_bars(), fear_greed=50))
    assert a.dominant_regime == "ranging"


def test_calm_no_news_fails_closed_event_risk():
    """P1-B: news provider unavailable must NOT silently clear event risk."""
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar

    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[OHLCVBar(**b) for b in _flat_bars()],
        fear_greed_index=50,
        metadata={
            "news_intelligence": {
                "news_available": False,
                "urgency": 0.0,
                "headline_count": 0,
            }
        },
    )
    a = RegimeEngineV2().assess(snap)
    assert a.dominant_regime == "event_risk"

def test_forecast_settings_has_regime_v2_flags():
    from sigforge.core.config.settings import ForecastSettings

    s = ForecastSettings()
    assert s.regime_v2_enabled is False
    assert s.regime_k1 > 0
    assert s.regime_k2 > 0
    assert s.regime_k3 > 0


def _make_forecast():
    from sigforge.layer2_forecast.schema import Forecast

    return Forecast(
        symbol="BTC/USDT", horizon=6, trend="up", confidence=0.7,
        forecast_return=0.03, forecast_price=105.0, direction_prob=0.7,
        volatility=0.02, risk_score=0.3,
    )


def test_to_prediction_accepts_distribution():
    from sigforge.application.adapters.forecast_to_prediction import to_prediction

    forecast = _make_forecast()
    dist = {"trending": 0.6, "ranging": 0.3, "high_volatility": 0.1}
    pred = to_prediction(forecast, regime="trending", regime_probability=dist)
    assert pred.regime_probability == dist


def test_to_prediction_legacy_one_hot_unchanged():
    from sigforge.application.adapters.forecast_to_prediction import to_prediction

    forecast = _make_forecast()
    pred = to_prediction(forecast, regime="trending")
    assert pred.regime_probability == {"trending": 1.0}

def test_pipeline_stashes_distribution_when_enabled():
    """When regime_v2_enabled, run_forecast writes distribution to metadata."""
    from sigforge.application import decision_pipeline as dp

    snap = _snap(_trend_bars(step=2.0))
    dp.maybe_stash_regime_v2(snap, enabled=True)
    assert "regime_v2" in snap.metadata
    assert abs(sum(snap.metadata["regime_v2"].values()) - 1.0) < 1e-9


def test_pipeline_no_stash_when_disabled():
    from sigforge.application import decision_pipeline as dp

    snap = _snap(_trend_bars(step=2.0))
    dp.maybe_stash_regime_v2(snap, enabled=False)
    assert "regime_v2" not in snap.metadata
