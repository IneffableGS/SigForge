from __future__ import annotations

VALID_TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")

_HORIZON_SCALE = {
    "1m": 0.25,
    "5m": 0.5,
    "15m": 0.75,
    "1h": 1.0,
    "4h": 1.5,
    "1d": 2.0,
}


def validate_timeframe(tf: str) -> str:
    normalized = tf.lower()
    if normalized not in VALID_TIMEFRAMES:
        raise ValueError(f"unsupported timeframe: {tf}; use one of {VALID_TIMEFRAMES}")
    return normalized


def resolve_horizon(base_horizon: int, timeframe: str) -> int:
    tf = validate_timeframe(timeframe)
    scaled = round(base_horizon * _HORIZON_SCALE[tf])
    return max(1, min(48, scaled))
