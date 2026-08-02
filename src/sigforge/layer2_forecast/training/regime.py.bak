from __future__ import annotations

import math

from sigforge.layer1_data.models import OHLCVBar


def detect_training_regime(bars: list[OHLCVBar]) -> str:
    """Lightweight OHLCV-only regime tag for training evaluation."""
    if len(bars) < 20:
        return "ranging"

    closes = [b.close for b in bars[-30:]]
    mean = sum(closes) / len(closes)
    variance = sum((x - mean) ** 2 for x in closes) / len(closes)
    volatility = math.sqrt(variance) / mean if mean else 0.0

    ma20 = sum(closes[-20:]) / min(20, len(closes))
    ma50_window = closes[-min(50, len(closes)) :]
    ma50 = sum(ma50_window) / len(ma50_window)

    if volatility > 0.035:
        return "high_volatility"
    if ma50 and abs(ma20 - ma50) / ma50 > 0.02:
        return "trending"
    return "ranging"
