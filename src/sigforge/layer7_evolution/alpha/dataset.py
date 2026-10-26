"""Deterministic production dataset reconstruction for SOL/USDT.

raw -> normalized -> features -> labels -> samples -> splits/capacity.

All transformations are pure pandas functions with no hidden state, so the
dataset is reproducible from the raw artifacts. Labels are close-to-close
forward returns aligned to the production horizon; direction labels use the
production threshold (``LABEL_THRESHOLD``). No BTC substitution, no
scalar fallback, no synthetic rows.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

FEATURE_LOOKBACK = 20  # 1h bars; matches production heuristic/structural window
LABEL_THRESHOLD = 0.001  # A.1 direction_label threshold

OHLCV_FEATURE_NAMES = (
    "momentum_5",
    "momentum_20",
    "volatility",
    "rsi_14",
    "volume_change",
    "hl_range",
)

_TREND_THRESHOLD = 0.02  # matches RegimeEngineV3
_VOL_THRESHOLD = 0.035  # matches RegimeEngineV3


def load_normalized_ohlcv(raw_dir: str | Path) -> pd.DataFrame:
    """Load raw klines, normalize timestamps, validate continuity."""

    raw = Path(raw_dir)
    df = pd.read_csv(raw / "klines_1h.csv")
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], format="ISO8601", utc=True)
    df = df.sort_values("timestamp_utc").drop_duplicates(subset=["timestamp_utc"]).reset_index(drop=True)
    gaps = df["timestamp_utc"].diff().dropna()
    if len(gaps) and (gaps != pd.Timedelta(hours=1)).any():
        bad = int((gaps != pd.Timedelta(hours=1)).sum())
        raise ValueError(f"normalized OHLCV contains {bad} non-1h gap(s)")
    return df


def build_features(df: pd.DataFrame, *, lookback: int = FEATURE_LOOKBACK) -> pd.DataFrame:
    """OHLCV feature contract used by production forecast layer training (A.1)."""

    out = df[["timestamp_utc", "close", "volume"]].copy()
    out = out.set_index("timestamp_utc")
    ret = out["close"].pct_change()
    out["momentum_5"] = out["close"].pct_change(5)
    out["momentum_20"] = out["close"].pct_change(20)
    out["volatility"] = ret.rolling(lookback).std()
    delta = out["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - 100 / (1 + rs)
    out["rsi_14"] = rsi.where(loss > 0, 100.0)  # no losses in window -> overbought
    out["volume_change"] = out["volume"].pct_change(20)
    df_idx = df.set_index("timestamp_utc")
    out["hl_range"] = (df_idx["high"] - df_idx["low"]) / out["close"]
    out["close"] = out["close"]  # retained for label alignment only
    out = out.reset_index()
    return out[["timestamp_utc", "close", *OHLCV_FEATURE_NAMES]]


def build_labels(
    df: pd.DataFrame,
    *,
    horizons: tuple[int, ...] = (6, 12, 24),
    threshold: float = LABEL_THRESHOLD,
) -> pd.DataFrame:
    """Close-to-close forward returns and direction labels per horizon."""

    out = df[["timestamp_utc", "close"]].copy().set_index("timestamp_utc")
    for horizon in horizons:
        fwd = out["close"].shift(-horizon) / out["close"] - 1
        out[f"forward_return_{horizon}"] = fwd
        direction = fwd.apply(
            lambda value: (
                1
                if (not math.isnan(float(value))) and float(value) >= threshold
                else (-1 if (not math.isnan(float(value))) and float(value) <= -threshold else 0)
            )
        )
        out[f"direction_label_{horizon}"] = direction
    return out.reset_index()


def build_samples(
    features: pd.DataFrame,
    labels: pd.DataFrame,
    *,
    horizon: int,
) -> pd.DataFrame:
    """Merge features at t with the forward label (t, t+horizon] at t."""

    merged = features.merge(
        labels[["timestamp_utc", f"forward_return_{horizon}", f"direction_label_{horizon}"]],
        on="timestamp_utc",
        how="inner",
    )
    merged = merged.dropna(subset=list(OHLCV_FEATURE_NAMES) + [f"forward_return_{horizon}"]).copy()
    merged = merged.rename(columns={"close": "_close_now"})
    merged["_close_future"] = merged["_close_now"].shift(-horizon)
    merged = merged.dropna(subset=["_close_future"])
    merged["ts"] = merged["timestamp_utc"]
    return merged.reset_index(drop=True)


def _regime_label(row: pd.Series) -> str:
    """State-only regime label using the same thresholds as RegimeEngineV3."""

    vol = float(row.get("volatility") or 0.0)
    if vol > _VOL_THRESHOLD:
        return "high_volatility"
    return "ranging"  # trend proxy requires longer window; documented below


def dataset_capacity(
    samples: pd.DataFrame,
    *,
    horizon: int,
    feature_lookback: int,
    sampling_interval: int,
    purge_bars: int,
    embargo_bars: int,
    fractions: tuple[float, float, float] = (0.6, 0.2, 0.2),
) -> dict[str, Any]:
    """Compute raw/usable/independent sample counts and split capacity.

    Independent sampling keeps one sample every ``sampling_interval`` bars
    (non-overlapping prediction windows). The split is chronological
    train/calibration/OOS; the OOS boundary is moved forward by
    ``purge_bars`` to prevent feature/label overlap with training.
    """

    samples = samples.sort_values("ts").reset_index(drop=True)
    raw = len(samples)
    independent = samples.iloc[::sampling_interval].copy()
    n_indep = len(independent)
    train_end = int(n_indep * fractions[0])
    cal_end = train_end + int(n_indep * fractions[1])
    oos_start = max(cal_end, n_indep - int(n_indep * fractions[2]))
    oos_start = min(oos_start + purge_bars // sampling_interval, n_indep)

    oos_df = independent.iloc[oos_start:]
    oos = len(oos_df)
    indep_labels = independent[f"direction_label_{horizon}"].fillna(0).astype(int)
    oos_labels = oos_df[f"direction_label_{horizon}"].fillna(0).astype(int)
    return {
        "horizon": horizon,
        "raw_samples": raw,
        "usable_samples": raw,
        "independent_samples": n_indep,
        "train": train_end,
        "calibration": cal_end - train_end,
        "oos": oos,
        "long": int((indep_labels == 1).sum()),
        "short": int((indep_labels == -1).sum()),
        "neutral": int((indep_labels == 0).sum()),
        "oos_long": int((oos_labels == 1).sum()),
        "oos_short": int((oos_labels == -1).sum()),
        "oos_neutral": int((oos_labels == 0).sum()),
        "feature_lookback": feature_lookback,
        "sampling_interval": sampling_interval,
        "purge_bars": purge_bars,
        "embargo_bars": embargo_bars,
        "train_start": str(independent.iloc[0]["ts"]),
        "train_end": str(independent.iloc[max(0, train_end - 1)]["ts"]),
        "calibration_start": str(independent.iloc[min(train_end, n_indep - 1)]["ts"]),
        "calibration_end": str(independent.iloc[max(0, cal_end - 1)]["ts"]),
        "oos_start": str(independent.iloc[min(oos_start, n_indep - 1)]["ts"]),
        "oos_end": str(independent.iloc[n_indep - 1]["ts"]),
    }


def build_dataset_manifest(capacity: dict[str, Any], *, source: str) -> dict[str, Any]:
    """Wrap per-horizon capacity into a persisted dataset manifest."""

    return {
        "source": source,
        "symbol": "SOL/USDT",
        "timeframe": "1h",
        "feature_contract": list(OHLCV_FEATURE_NAMES),
        "label_definition": "close-to-close forward return; direction threshold 0.001",
        "capacity": capacity,
    }
