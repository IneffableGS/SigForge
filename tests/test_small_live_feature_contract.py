from __future__ import annotations

from sigforge.core.config.settings import load_sigforge_settings


def test_small_live_prediction_feature_set_is_ohlcv():
    settings = load_sigforge_settings("config/small_live")
    assert settings.forecast.prediction.feature_set == "ohlcv"
