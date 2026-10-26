"""Close-series statistics shared by L2 forecast features and the L2.5 factor registry.

Moved from ``layer2_forecast.training.ohlcv_features`` (unchanged) so the factor
layer does not import the forecast layer.
"""
from __future__ import annotations

import math


def momentum(closes: list[float], window: int) -> float:
    if len(closes) < 2:
        return 0.0
    lookback = min(window, len(closes) - 1)
    start = closes[-lookback - 1]
    if not start:
        return 0.0
    return (closes[-1] - start) / start


def volatility(closes: list[float], window: int) -> float:
    segment = closes[-min(len(closes), window) :]
    if len(segment) < 2:
        return 0.0
    mean = sum(segment) / len(segment)
    if not mean:
        return 0.0
    variance = sum((x - mean) ** 2 for x in segment) / len(segment)
    return math.sqrt(variance) / mean


def rsi(closes: list[float], period: int) -> float:
    if len(closes) < period + 1:
        return 0.5
    gains = 0.0
    losses = 0.0
    segment = closes[-(period + 1) :]
    for i in range(1, len(segment)):
        delta = segment[i] - segment[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    if losses == 0:
        return 1.0 if gains > 0 else 0.5
    rs = gains / losses
    return rs / (1.0 + rs)
