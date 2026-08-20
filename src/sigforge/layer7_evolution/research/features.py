"""Vectorized causal feature/signal construction (strictly backward-looking).

This is the fast, reproducible path for real-data evaluation. Every column is
computed with rolling/shift operators that only use past bars, so it is
equivalent to the per-index signal functions but O(n) instead of O(n^2).
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from sigforge.layer1_data.models import OHLCVBar


def build_causal_frame(
    bars: Sequence[OHLCVBar],
    funding: Sequence[float | None] | None = None,
    *,
    vol_threshold: float = 0.035,
    trend_threshold: float = 0.02,
) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
        }
    )
    ret = df["close"].pct_change()

    df["momentum_24"] = df["close"].pct_change(24)
    df["momentum_20"] = df["close"].pct_change(20)
    df["volatility_20"] = ret.rolling(20).std()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50.0)
    df["rsi_14"] = rsi

    df["donchian_prior_high"] = df["high"].rolling(20).max().shift(1)
    df["donchian_prior_low"] = df["low"].rolling(20).min().shift(1)

    mom = df["momentum_20"]
    regime = pd.Series("ranging", index=df.index, dtype="object")
    regime[df["volatility_20"] > vol_threshold] = "high_volatility"
    regime[(df["volatility_20"].notna()) & (mom.abs() > trend_threshold) & (df["volatility_20"] <= vol_threshold)] = "trending"
    df["regime"] = regime

    if funding is not None:
        df["funding_rate"] = pd.Series([float(v) if v is not None else np.nan for v in funding], index=df.index)
    else:
        df["funding_rate"] = np.nan

    return df


def signal_columns(frame: pd.DataFrame) -> dict[str, list[int]]:
    """Return per-hypothesis causal signal arrays aligned to bars."""
    mom = frame["momentum_24"]
    mom_signal = np.where(mom > 0.005, 1, np.where(mom < -0.005, -1, 0))

    rsi = frame["rsi_14"]
    mr_signal = np.where(rsi < 30.0, 1, np.where(rsi > 70.0, -1, 0))

    close = frame["close"]
    prior_high = frame["donchian_prior_high"]
    prior_low = frame["donchian_prior_low"]
    volb_signal = np.where(close > prior_high, 1, np.where(close < prior_low, -1, 0))

    trending = (frame["regime"] == "trending").to_numpy()
    rgmom_signal = np.where(trending, mom_signal, 0)

    funding = frame["funding_rate"].to_numpy()
    fund_signal = np.where(
        np.isnan(funding),
        0,
        np.where(funding < -0.0005, 1, np.where(funding > 0.0005, -1, 0)),
    )

    return {
        "MOM-1": [int(v) for v in mom_signal],
        "MR-1": [int(v) for v in mr_signal],
        "VOLB-1": [int(v) for v in volb_signal],
        "RGMOM-1": [int(v) for v in rgmom_signal],
        "FUND-1": [int(v) for v in fund_signal],
    }


def regime_columns(frame: pd.DataFrame) -> list[str]:
    return frame["regime"].astype(str).tolist()
