from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.ohlcv_features import OHLCV_FEATURE_NAMES, extract_ohlcv_features

DERIVATIVE_FEATURE_NAMES: list[str] = [
    "funding_rate",
    "funding_ma_3",
    "funding_zscore",
    "oi_change_5",
    "oi_change_20",
]

HORIZON_FEATURE_NAME = "horizon_norm"

EXTENDED_FEATURE_NAMES: list[str] = OHLCV_FEATURE_NAMES + DERIVATIVE_FEATURE_NAMES
JOINT_FEATURE_NAMES: list[str] = EXTENDED_FEATURE_NAMES + [HORIZON_FEATURE_NAME]


def extract_extended_features(
    bars: list[OHLCVBar],
    *,
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
) -> dict[str, float]:
    feats = extract_ohlcv_features(bars)
    n = len(bars)
    funding = funding_rates or [0.0] * n
    oi = open_interest or [0.0] * n

    if n == 0:
        return {name: 0.0 for name in EXTENDED_FEATURE_NAMES}

    rate = funding[-1] if funding else 0.0
    ma3 = sum(funding[-3:]) / min(3, len(funding)) if funding else 0.0
    std_window = funding[-20:] if len(funding) >= 20 else funding
    if std_window:
        mean = sum(std_window) / len(std_window)
        variance = sum((x - mean) ** 2 for x in std_window) / len(std_window)
        std = variance**0.5
        zscore = (rate - mean) / std if std > 1e-12 else 0.0
    else:
        zscore = 0.0

    feats.update(
        {
            "funding_rate": rate,
            "funding_ma_3": ma3,
            "funding_zscore": max(min(zscore, 3.0), -3.0),
            "oi_change_5": _pct_change(oi, 5),
            "oi_change_20": _pct_change(oi, 20),
        }
    )
    return feats


def _pct_change(series: list[float], window: int) -> float:
    if len(series) <= window or series[-window - 1] == 0:
        return 0.0
    start = series[-window - 1]
    end = series[-1]
    return (end - start) / start
