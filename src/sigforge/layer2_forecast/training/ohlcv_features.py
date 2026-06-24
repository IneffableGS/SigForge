from __future__ import annotations

import math

from sigforge.layer1_data.models import OHLCVBar

OHLCV_FEATURE_NAMES: list[str] = [
    "momentum_5",
    "momentum_20",
    "volatility",
    "rsi_14",
    "volume_change",
    "hl_range",
]


def extract_ohlcv_features(bars: list[OHLCVBar]) -> dict[str, float]:
    if not bars:
        return {name: 0.0 for name in OHLCV_FEATURE_NAMES}

    closes = [b.close for b in bars]
    volumes = [b.volume for b in bars]
    last = closes[-1]

    feats: dict[str, float] = {
        "momentum_5": _momentum(closes, 5),
        "momentum_20": _momentum(closes, 20),
        "volatility": _volatility(closes, 20),
        "rsi_14": _rsi(closes, 14),
        "volume_change": _volume_change(volumes, 5),
        "hl_range": _hl_range(bars[-1], last),
    }
    return feats


def features_vector(features: dict[str, float], names: list[str] | None = None) -> list[float]:
    keys = names or OHLCV_FEATURE_NAMES
    return [float(features.get(k, 0.0)) for k in keys]


def _momentum(closes: list[float], window: int) -> float:
    if len(closes) < 2:
        return 0.0
    lookback = min(window, len(closes) - 1)
    start = closes[-lookback - 1]
    if not start:
        return 0.0
    return (closes[-1] - start) / start


def _volatility(closes: list[float], window: int) -> float:
    segment = closes[-min(len(closes), window) :]
    if len(segment) < 2:
        return 0.0
    mean = sum(segment) / len(segment)
    if not mean:
        return 0.0
    variance = sum((x - mean) ** 2 for x in segment) / len(segment)
    return math.sqrt(variance) / mean


def _rsi(closes: list[float], period: int) -> float:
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


def _volume_change(volumes: list[float], window: int) -> float:
    if len(volumes) < window + 1:
        return 0.0
    recent = sum(volumes[-window:]) / window
    prior = sum(volumes[-window * 2 : -window]) / window if len(volumes) >= window * 2 else recent
    if not prior:
        return 0.0
    return (recent - prior) / prior


def _hl_range(bar: OHLCVBar, close: float) -> float:
    if not close:
        return 0.0
    return (bar.high - bar.low) / close
