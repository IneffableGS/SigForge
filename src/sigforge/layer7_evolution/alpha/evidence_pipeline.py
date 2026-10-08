"""SOL/USDT OHLCV-only production alpha evidence pipeline.

Checkpoint 3-5: purged/embargoed walk-forward OOS evaluation, calibration
with a fit/evaluation split, measured edge certification from empirical OOS
forward returns, and a conservative TCA-derived ``min_edge_bps``.

No heuristic/confidence edge, no BTC/demo/testnet substitution, no fabricated
observations. Any insufficient sample fails closed (``None``).
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.calibration import brier_score, reliability_bins
from sigforge.layer2_forecast.training.calibrator import IsotonicCalibrator
from sigforge.layer2_forecast.training.purged_cv import walkforward_oos_indices
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer7_evolution.alpha.dataset import (
    FEATURE_LOOKBACK,
    OHLCV_FEATURE_NAMES,
    build_features,
)


@dataclass(frozen=True)
class OosPoint:
    ts: str
    raw_prob: float
    label: int
    forward_return: float
    regime: str


@dataclass(frozen=True)
class CalibrationEvaluationReport:
    samples: int
    calibration_samples: int
    evaluation_samples: int
    brier_score: float
    reliability_bins: list[dict]
    directional_accuracy: float
    directional_accuracy_ci: dict[str, float]
    bucket_returns: list[dict]
    long_samples: int
    short_samples: int
    long_accuracy: float
    short_accuracy: float
    strategy_return_bps: list[float]
    max_drawdown_bps: float
    tail_p05_bps: float


def run_walkforward_oos(
    bars: list[OHLCVBar],
    *,
    horizon: int = 6,
    min_train_samples: int = 60,
    step: int = 6,
    purge_gap: int = 26,
    embargo_pct: float = 0.0,
    classifier_cls: type | None = None,
) -> list[OosPoint]:
    """Purged/embargoed walk-forward OOS predictions for one horizon.

    Every test point is predicted by a model trained only on bars before
    ``test_index - purge_gap``; test points are ``step`` bars apart
    (non-overlapping prediction windows). Returns raw probabilities.
    """

    from datetime import timezone

    import pandas as pd

    df = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                [datetime.fromtimestamp(bar.timestamp / 1000, tz=timezone.utc) for bar in bars],
                utc=True,
            ),
            "open": [bar.open for bar in bars],
            "high": [bar.high for bar in bars],
            "low": [bar.low for bar in bars],
            "close": [bar.close for bar in bars],
            "volume": [bar.volume for bar in bars],
        }
    )
    features = build_features(df, lookback=FEATURE_LOOKBACK)
    features = features.dropna(subset=list(OHLCV_FEATURE_NAMES)).reset_index(drop=True)
    closes = features["close"].to_numpy()
    timestamps = features["timestamp_utc"].to_numpy()
    vols = features["volatility"].to_numpy()
    n = len(features)
    forward = [closes[i + horizon] / closes[i] - 1 for i in range(n - horizon)]
    forward += [0.0] * horizon
    labels = [1 if value > 0.001 else 0 for value in forward]
    rows = features[list(OHLCV_FEATURE_NAMES)].to_numpy()
    if n < min_train_samples + 1:
        raise ValueError(
            f"insufficient training rows: {n} < {min_train_samples + 1}"
        )
    pairs = walkforward_oos_indices(
        n,
        min_train_samples=min_train_samples,
        step=step,
        purge_gap=purge_gap,
        embargo_pct=embargo_pct,
    )
    cls = classifier_cls or _default_classifier()
    points: list[OosPoint] = []
    for train_end, test_i in pairs:
        model = cls()
        X = rows[:train_end]
        y = labels[:train_end]
        model.fit(X, y)
        raw = _prob_up(model, list(rows[test_i]))
        points.append(
            OosPoint(
                ts=str(timestamps[test_i]),
                raw_prob=raw,
                label=labels[test_i],
                forward_return=forward[test_i],
                regime="high_volatility" if vols[test_i] > 0.035 else "ranging",
            )
        )
    return points


def train_final_artifact(
    bars: list[OHLCVBar],
    *,
    horizon: int = 6,
    min_train_samples: int = 60,
    purge_gap: int = 26,
    classifier_cls: type | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Train the deployable SOL artifact on data before the final OOS boundary.

    The training window ends at ``n - purge_gap`` so the artifact never sees
    the final evaluation slice. Returns (model, window provenance).
    """

    from datetime import timezone

    import pandas as pd

    df = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                [datetime.fromtimestamp(bar.timestamp / 1000, tz=timezone.utc) for bar in bars],
                utc=True,
            ),
            "open": [bar.open for bar in bars],
            "high": [bar.high for bar in bars],
            "low": [bar.low for bar in bars],
            "close": [bar.close for bar in bars],
            "volume": [bar.volume for bar in bars],
        }
    )
    features = build_features(df, lookback=FEATURE_LOOKBACK)
    features = features.dropna(subset=list(OHLCV_FEATURE_NAMES)).reset_index(drop=True)
    closes = features["close"].to_numpy()
    n = len(features)
    train_end = max(min_train_samples, n - purge_gap)
    rows = features[list(OHLCV_FEATURE_NAMES)].to_numpy()
    forward = [closes[i + horizon] / closes[i] - 1 for i in range(n - horizon)]
    labels = [1 if value > 0.001 else 0 for value in forward]
    cls = classifier_cls or _default_classifier()
    model = cls()
    model.fit(rows[:train_end], labels[:train_end])
    window = {
        "train_end": train_end,
        "train_end_ts": str(features["timestamp_utc"].iloc[train_end - 1]),
        "feature_set": "ohlcv",
        "horizon": horizon,
        "purge_gap": purge_gap,
        "feature_names": list(OHLCV_FEATURE_NAMES),
        "train_samples": train_end,
    }
    return model, window


def _default_classifier() -> type:
    from sklearn.linear_model import LogisticRegression

    return lambda: LogisticRegression(max_iter=2000, C=1.0)


def _prob_up(model: Any, x: list[float]) -> float:
    proba = model.predict_proba([x])[0]
    if len(proba) == 1:
        return float(proba[0])
    return float(proba[1])


def _wilson_ci(positive: int, total: int) -> dict[str, float]:
    if total == 0:
        return {"low": 0.0, "high": 1.0}
    p = positive / total
    z = 1.96
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return {"low": round(max(0.0, centre - half), 4), "high": round(min(1.0, centre + half), 4)}


def calibrate_and_evaluate(
    points: list[OosPoint],
    *,
    calibration_frac: float = 0.4,
    n_bins: int = 10,
) -> CalibrationEvaluationReport:
    """Fit isotonic calibration on the earliest OOS slice, evaluate the rest.

    The calibration slice and evaluation slice never overlap, so calibrated
    probabilities on the evaluation slice are genuinely out-of-sample.
    """

    ordered = sorted(points, key=lambda p: p.ts)
    split = int(len(ordered) * calibration_frac)
    cal = ordered[:split]
    eval_points = ordered[split:]
    if not cal or not eval_points:
        raise ValueError("calibration split produced an empty slice")
    calibrator = IsotonicCalibrator().fit(
        [p.raw_prob for p in cal], [p.label for p in cal]
    )
    calibrated = calibrator.transform_batch([p.raw_prob for p in eval_points])
    eval_true = [p.label for p in eval_points]

    brier = brier_score(eval_true, calibrated)
    bins = reliability_bins(eval_true, calibrated, n_bins=n_bins)
    pred_up = [prob > 0.5 for prob in calibrated]
    acc = sum(int(pu) == yt for pu, yt in zip(pred_up, eval_true, strict=True)) / len(eval_true)
    acc_ci = _wilson_ci(int(sum(int(pu) == yt for pu, yt in zip(pred_up, eval_true, strict=True))), len(eval_true))

    bucket_returns: list[dict] = []
    bucket_map: dict[int, list[float]] = {}
    for point, prob in zip(eval_points, calibrated, strict=True):
        idx = min(int(prob * 10), 9)
        bucket_map.setdefault(idx, []).append(point.forward_return * 10000)
    for idx in sorted(bucket_map):
        returns = bucket_map[idx]
        bucket_returns.append(
            {
                "bucket": idx,
                "count": len(returns),
                "mean_return_bps": round(statistics.mean(returns), 3),
            }
        )

    long_idx = [i for i, pu in enumerate(pred_up) if pu]
    short_idx = [i for i, pu in enumerate(pred_up) if not pu]
    long_acc = sum(eval_true[i] for i in long_idx) / len(long_idx) if long_idx else 0.0
    short_acc = sum(1 - eval_true[i] for i in short_idx) / len(short_idx) if short_idx else 0.0

    strategy = [
        point.forward_return * 10000 if pu else -point.forward_return * 10000
        for point, pu in zip(eval_points, pred_up, strict=True)
    ]
    peak = 0.0
    running = 0.0
    max_dd = 0.0
    for value in strategy:
        running += value
        peak = max(peak, running)
        max_dd = max(max_dd, peak - running)
    tail = sorted(strategy)[max(0, int(len(strategy) * 0.05) - 1)] if strategy else 0.0

    return CalibrationEvaluationReport(
        samples=len(points),
        calibration_samples=len(cal),
        evaluation_samples=len(eval_points),
        brier_score=round(brier, 6),
        reliability_bins=bins,
        directional_accuracy=round(acc, 4),
        directional_accuracy_ci=acc_ci,
        bucket_returns=bucket_returns,
        long_samples=len(long_idx),
        short_samples=len(short_idx),
        long_accuracy=round(long_acc, 4),
        short_accuracy=round(short_acc, 4),
        strategy_return_bps=[round(v, 3) for v in strategy],
        max_drawdown_bps=round(max_dd, 3),
        tail_p05_bps=round(tail, 3),
    )


def _edge_stats(
    returns_bps: list[float],
    cost_bps: float,
    min_samples: int,
    min_edge_bps: float,
) -> dict[str, Any]:
    if len(returns_bps) < min_samples:
        return {
            "edge_bps": None,
            "sample_count": len(returns_bps),
            "mean_return_bps": None,
            "confidence_interval": None,
            "gross_confidence_interval": None,
            "certified": False,
        }
    mean = statistics.mean(returns_bps)
    edge = mean - cost_bps
    std = statistics.stdev(returns_bps) if len(returns_bps) > 1 else 0.0
    se = std / math.sqrt(len(returns_bps))
    ci = {"low": round(edge - 1.96 * se, 3), "high": round(edge + 1.96 * se, 3)}
    gross_ci = {"low": round(mean - 1.96 * se, 3), "high": round(mean + 1.96 * se, 3)}
    certified = ci["low"] >= min_edge_bps
    return {
        "edge_bps": round(edge, 3),
        "sample_count": len(returns_bps),
        "mean_return_bps": round(mean, 3),
        "confidence_interval": ci,
        "gross_confidence_interval": gross_ci,
        "certified": certified,
    }


def compute_measured_edge(
    points: list[OosPoint],
    *,
    cost_bps: float,
    min_samples: int = 10,
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
) -> dict[str, Any]:
    """Measured edge from empirical OOS returns, per direction.

    long  = mean(forward_return_bps | prob > 0.5) - cost
    short = mean(-forward_return_bps | prob <= 0.5) - cost
    """

    long_returns = [
        p.forward_return * 10000 for p in points if p.raw_prob > 0.5
    ]
    short_returns = [
        -p.forward_return * 10000 for p in points if p.raw_prob <= 0.5
    ]
    return {
        "long": _edge_stats(long_returns, cost_bps, min_samples, min_edge_bps),
        "short": _edge_stats(short_returns, cost_bps, min_samples, min_edge_bps),
        "cost_bps": cost_bps,
        "measurement_source": "measured",
        "derivation": "oos_aligned_forward_returns_mean_v1.0",
    }


def conservative_tca(
    *,
    notional_usdt: float,
    funding_rate: float | None = None,
    statistical_buffer_bps: float = 5.0,
) -> dict[str, Any]:
    """Conservative TCA model with explicit provenance (no fake observations).

    All cost components are conservative estimates sourced from Binance's
    published fee schedule and conservative market assumptions, marked
    ``estimated/conservative``. ``min_edge_bps`` = total cost + buffer.
    """

    fee_rt_bps = 10.0  # VIP0 taker 0.05% x2 (open+close) = 10 bps
    spread_bps = 1.5  # 2 x 0.75 bps conservative half-spread
    slippage_bps = 3.0  # 2 x 1.5 bps conservative p75 slippage (no live fills yet)
    funding_bps = (
        (abs(funding_rate) if funding_rate is not None else 0.0001)
        * (6.0 / 8.0)
        * 10000.0
        * 2.0  # conservative 2x
    )
    impact_bps = 0.5  # small notional (<10 USDT) latency/impact
    precision_bps = 0.5  # step-size rounding at minExec boundary
    components = {
        "fee_bps": fee_rt_bps,
        "spread_bps": spread_bps,
        "slippage_bps": slippage_bps,
        "funding_bps": round(funding_bps, 4),
        "impact_bps": impact_bps,
        "precision_bps": precision_bps,
    }
    total = sum(components.values())
    return {
        "notional_usdt": notional_usdt,
        "components": components,
        "conservative_total_cost_bps": round(total, 4),
        "statistical_buffer_bps": statistical_buffer_bps,
        "min_edge_bps": round(total + statistical_buffer_bps, 4),
        "provenance": {
            "type": "conservative_estimate",
            "sources": [
                "binance_fee_schedule_vip0_taker_0.05pct",
                "conservative_market_assumptions_no_live_fills",
            ],
            "assumptions": {
                "spread_bps": "2 x 0.75 p50 half-spread estimate",
                "slippage_bps": "2 x 1.5 p75 estimate, no observed fills",
                "funding": "1 settlement x 6/8 horizon x 2x buffer",
                "impact": "0.5 bps small-notional estimate",
                "precision": "0.5 bps step-rounding at 5.28 USDT vs minExec 5.0",
            },
            "uncertainty": "high - no live TCA observations; conservative percentiles used",
        },
    }
