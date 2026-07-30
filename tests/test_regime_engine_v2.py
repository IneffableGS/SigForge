from __future__ import annotations

import math

from sigforge.layer2_forecast.regime_engine_v2 import (
    REGIME_CLASSES,
    RegimeAssessment,
    RegimeEngineV2,
)


def _snap(bars, *, fear_greed=50, urgency=None):
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar

    meta = {}
    if urgency is not None:
        meta["news_intelligence"] = {"urgency": urgency}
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
