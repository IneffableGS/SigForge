from __future__ import annotations

import math

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2


def detect_training_regime(bars: list[OHLCVBar]) -> str:
    """Lightweight OHLCV-only regime tag for training evaluation (delegates to RegimeEngineV2)."""
    if not bars:
        snapshot = MarketSnapshot(symbol='SYNTHETIC', ohlcv=[])
    else:
        snapshot = MarketSnapshot(symbol='SYNTHETIC', ohlcv=bars)
    engine = RegimeEngineV2()
    assessment = engine.assess(snapshot)
    return assessment.dominant_regime