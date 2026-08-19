"""SOL/USDT 6h Alpha Research & Evidence Search (research-only).

Systematically compares OHLCV-derived feature sets and sklearn-compatible
model families under a strict research/calibration/locked-OOS layering so the
final OOS is evaluated exactly once. Nothing here writes to production
authority/gates; all outputs are research artifacts.

Certification bar (unchanged): locked-OOS net edge (gross - 17 bps TCA)
95% CI lower bound must be >= 22 bps.
"""

from __future__ import annotations

import math
import statistics
from typing import Any

import pandas as pd

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.evidence_pipeline import OosPoint

BASE_FEATURES = (
    "momentum_5",
    "momentum_20",
    "volatility",
    "rsi_14",
    "volume_change",
    "hl_range",
)

EXPANDED_FEATURE_NAMES = (
    # baseline
    *BASE_FEATURES,
    # multi-scale returns
    "ret_1",
    "ret_3",
    "ret_6",
    "ret_12",
    "ret_24",
    # realized volatility
    "vol_6",
    "vol_12",
    "vol_24",
    "vol_ratio_6_24",
    # ATR / range / candle structure
    "atr_14",
    "body_ratio",
    "upper_wick",
    "lower_wick",
    # trend / breakout / mean-reversion
    "zscore_20",
    "close_vs_ma20",
    "close_vs_ma50",
    "ma_gap_20_50",
    "max_20_gap",
    "min_20_gap",
    # volume / price interaction
    "volume_zscore_20",
    "vol_price_corr_20",
    # distribution shape
    "ret_skew_20",
    "ret_kurt_20",
    # volatility-adjusted momentum
    "vol_adj_momentum",
)


def build_expanded_features(df: pd.DataFrame) -> pd.DataFrame:
    """Vectorized OHLCV feature expansion (t and past only)."""

    out = df[["timestamp_utc", "open", "high", "low", "close", "volume"]].copy()
    close = out["close"]
    high = out["high"]
    low = out["low"]
    volume = out["volume"]
    ret = close.pct_change()

    # baseline OHLCV contract (must be present for the control model)
    out["momentum_5"] = close.pct_change(5)
    out["momentum_20"] = close.pct_change(20)
    out["volatility"] = ret.rolling(20).std()
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - 100 / (1 + rs)
    out["rsi_14"] = rsi.where(loss > 0, 100.0)
    out["volume_change"] = volume.pct_change(20)
    out["hl_range"] = (high - low) / close

    for window in (1, 3, 6, 12, 24):
        out[f"ret_{window}"] = close.pct_change(window)
    for window in (6, 12, 24):
        out[f"vol_{window}"] = ret.rolling(window).std()
    out["vol_ratio_6_24"] = out["vol_6"] / out["vol_24"]

    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    out["atr_14"] = tr.rolling(14).mean()
    rng = (high - low).replace(0, pd.NA)
    out["body_ratio"] = (close - out["open"]).abs() / rng
    out["upper_wick"] = (high - pd.concat([close, out["open"]], axis=1).max(axis=1)) / rng
    out["lower_wick"] = (pd.concat([close, out["open"]], axis=1).min(axis=1) - low) / rng

    ma20 = close.rolling(20).mean()
    ma50 = close.rolling(50).mean()
    std20 = close.rolling(20).std()
    out["zscore_20"] = (close - ma20) / std20.replace(0, pd.NA)
    out["close_vs_ma20"] = close / ma20 - 1
    out["close_vs_ma50"] = close / ma50 - 1
    out["ma_gap_20_50"] = (ma20 - ma50) / ma50.replace(0, pd.NA)
    out["max_20_gap"] = high.rolling(20).max() / close - 1
    out["min_20_gap"] = close / low.rolling(20).min() - 1

    out["volume_zscore_20"] = (volume - volume.rolling(20).mean()) / volume.rolling(20).std().replace(0, pd.NA)
    out["vol_price_corr_20"] = volume.rolling(20).corr(ret.abs())
    out["ret_skew_20"] = ret.rolling(20).skew()
    out["ret_kurt_20"] = ret.rolling(20).kurt()
    out["vol_adj_momentum"] = out["ret_12"] / out["vol_12"].replace(0, pd.NA)

    return out[["timestamp_utc", "close", *EXPANDED_FEATURE_NAMES]]


def _factory(name: str):
    from sklearn.ensemble import (
        ExtraTreesClassifier,
        GradientBoostingClassifier,
        HistGradientBoostingClassifier,
        RandomForestClassifier,
    )
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    factories = {
        "logistic": lambda: make_pipeline(
            StandardScaler(), LogisticRegression(solver="liblinear", max_iter=1000, C=1.0)
        ),
        "logistic_l2": lambda: make_pipeline(
            StandardScaler(), LogisticRegression(solver="liblinear", max_iter=1000, C=0.5)
        ),
        "extra_trees": lambda: ExtraTreesClassifier(
            n_estimators=80, max_depth=8, min_samples_leaf=20, n_jobs=-1, random_state=42
        ),
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=80, max_depth=8, min_samples_leaf=20, n_jobs=-1, random_state=42
        ),
        "gradient_boosting": lambda: GradientBoostingClassifier(
            n_estimators=60, max_depth=2, min_samples_leaf=20, learning_rate=0.08,
            subsample=0.8, random_state=42,
        ),
        "hist_gradient_boosting": lambda: HistGradientBoostingClassifier(
            max_iter=120, max_depth=4, min_samples_leaf=20, random_state=42
        ),
    }
    if name not in factories:
        raise ValueError(f"unknown model factory: {name}")
    return factories[name]()


def _prob_up(model: Any, x: list[float]) -> float:
    proba = model.predict_proba([x])[0]
    if len(proba) == 1:
        return float(proba[0])
    return float(proba[1])


def run_chunked_walkforward(
    bars: list[OHLCVBar],
    *,
    horizon: int = 6,
    feature_names: tuple[str, ...] = EXPANDED_FEATURE_NAMES,
    model_factory: str = "logistic",
    retrain_every: int = 30,
    purge_gap: int = 26,
    embargo_bars: int = 6,
    min_train_samples: int = 60,
) -> tuple[list[OosPoint], int]:
    """Chunked purged/embargoed walk-forward with bounded retraining.

    The model is retrained every ``retrain_every`` test points using only data
    strictly before the current test index minus ``purge_gap``; intermediate
    test points reuse that model (trained on even older data, so no leakage).
    """

    from datetime import datetime, timezone

    df = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                [datetime.fromtimestamp(b.timestamp / 1000, tz=timezone.utc) for b in bars],
                utc=True,
            ),
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars],
        }
    )
    feats = build_expanded_features(df)
    feats = feats.dropna(subset=list(feature_names)).reset_index(drop=True)
    closes = feats["close"].to_numpy()
    timestamps = feats["timestamp_utc"].to_numpy()
    vols = feats["volatility"].to_numpy() if "volatility" in feature_names else feats["vol_24"].to_numpy()
    n = len(feats)
    forward = [closes[i + horizon] / closes[i] - 1 for i in range(n - horizon)] + [0.0] * horizon
    labels = [1 if value > 0.001 else 0 for value in forward]
    X = feats[list(feature_names)].to_numpy()

    points: list[OosPoint] = []
    train_count = 0
    test_indices = list(range(min_train_samples, n - horizon, embargo_bars))
    for chunk_start in range(0, len(test_indices), retrain_every):
        chunk = test_indices[chunk_start : chunk_start + retrain_every]
        anchor = chunk[0]
        train_end = anchor - purge_gap
        if train_end < min_train_samples:
            continue
        model = _factory(model_factory)
        model.fit(X[:train_end], labels[:train_end])
        train_count += 1
        for test_i in chunk:
            if test_i >= n - horizon:
                continue
            points.append(
                OosPoint(
                    ts=str(timestamps[test_i]),
                    raw_prob=_prob_up(model, list(X[test_i])),
                    label=labels[test_i],
                    forward_return=forward[test_i],
                    regime="high_volatility" if vols[test_i] > 0.035 else "ranging",
                )
            )
    return points, train_count


def split_research_layers(
    points: list[OosPoint],
    *,
    research_frac: float = 0.6,
    cal_frac: float = 0.2,
) -> dict[str, list[OosPoint]]:
    """Chronological research / calibration / locked-OOS split (disjoint)."""

    ordered = sorted(points, key=lambda p: p.ts)
    n = len(ordered)
    research_end = int(n * research_frac)
    cal_end = research_end + int(n * cal_frac)
    return {
        "research": ordered[:research_end],
        "cal": ordered[research_end:cal_end],
        "locked_oos": ordered[cal_end:],
    }


def select_best_model(results: dict[str, dict[str, float]]) -> str:
    """Pick the model with the lowest research-slice Brier."""

    return min(results, key=lambda name: results[name]["research_brier"])


def _net_edge(points: list[OosPoint], threshold: float, cost_bps: float) -> dict[str, Any]:
    realized = [
        p.forward_return * 10000 if p.raw_prob > threshold else -p.forward_return * 10000
        for p in points
    ]
    if not realized:
        return {"net_edge_bps": None, "confidence_interval": None, "samples": 0, "gross_bps": None}
    gross = statistics.mean(realized)
    net = gross - cost_bps
    se = statistics.stdev(realized) / math.sqrt(len(realized)) if len(realized) > 1 else 0.0
    return {
        "net_edge_bps": round(net, 3),
        "gross_bps": round(gross, 3),
        "samples": len(realized),
        "confidence_interval": {
            "low": round(net - 1.96 * se, 3),
            "high": round(net + 1.96 * se, 3),
        },
    }


def select_threshold(
    cal_points: list[OosPoint],
    *,
    thresholds: tuple[float, ...] = (0.50, 0.55, 0.60, 0.65, 0.70),
    cost_bps: float = 17.0,
) -> float:
    """Choose the threshold with the highest calibration-slice net edge."""

    best_t = thresholds[0]
    best_edge = -1e18
    for threshold in thresholds:
        edge = _net_edge(cal_points, threshold, cost_bps)["net_edge_bps"]
        if edge is not None and edge > best_edge:
            best_edge = edge
            best_t = threshold
    return best_t


def evaluate_locked_oos(
    locked_points: list[OosPoint],
    *,
    threshold: float,
    cost_bps: float = 17.0,
) -> dict[str, Any]:
    """Single locked-OOS evaluation with Brier, accuracy and net edge."""

    from sigforge.layer2_forecast.training.calibration import brier_score

    pred_up = [p.raw_prob > threshold for p in locked_points]
    true = [p.label for p in locked_points]
    brier = brier_score(true, [1.0 if pu else 0.0 for pu in pred_up])
    acc = sum(int(pu) == yt for pu, yt in zip(pred_up, true, strict=True)) / len(true) if true else 0.0
    edge = _net_edge(locked_points, threshold, cost_bps)
    return {
        "samples": len(locked_points),
        "threshold": threshold,
        "brier": round(brier, 5),
        "accuracy": round(acc, 4),
        "cost_bps": cost_bps,
        **edge,
        "certification_lower_bound": edge["confidence_interval"]["low"] if edge["confidence_interval"] else None,
        "certified": bool(
            edge["confidence_interval"]
            and edge["confidence_interval"]["low"] is not None
            and edge["confidence_interval"]["low"] >= 22.0
        ),
    }


def regime_research(points: list[OosPoint], *, cost_bps: float = 17.0) -> dict[str, dict[str, Any]]:
    """Per-regime descriptive net edge on the given slice (research-only)."""

    out: dict[str, dict[str, Any]] = {}
    regimes = {p.regime for p in points}
    for regime in sorted(regimes):
        subset = [p for p in points if p.regime == regime]
        out[regime] = {
            "samples": len(subset),
            "long": sum(1 for p in subset if p.raw_prob > 0.5),
            "short": sum(1 for p in subset if p.raw_prob <= 0.5),
            **_net_edge(subset, 0.5, cost_bps),
        }
    return out
