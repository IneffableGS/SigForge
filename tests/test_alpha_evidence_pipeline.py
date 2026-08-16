from __future__ import annotations

import math
from pathlib import Path

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.evidence_pipeline import (
    OosPoint,
    calibrate_and_evaluate,
    compute_measured_edge,
    conservative_tca,
    _edge_stats,
    run_walkforward_oos,
    train_final_artifact,
)


def _bars(n: int = 200, seed: int = 1) -> list[OHLCVBar]:
    import random

    rng = random.Random(seed)
    price = 100.0
    bars: list[OHLCVBar] = []
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(n):
        price *= 1 + rng.uniform(-0.01, 0.01)
        bars.append(
            OHLCVBar(
                timestamp=int((start + timedelta(hours=i)).timestamp() * 1000),
                open=price,
                high=price * 1.002,
                low=price * 0.998,
                close=price,
                volume=1000.0,
                is_closed=True,
            )
        )
    return bars


def test_run_walkforward_oos_produces_purged_points() -> None:
    bars = _bars(300)
    points = run_walkforward_oos(
        bars,
        horizon=6,
        min_train_samples=60,
        step=6,
        purge_gap=26,
        classifier_cls=None,  # default LogisticRegression
    )
    assert len(points) > 10
    for point in points:
        assert isinstance(point, OosPoint)
        assert 0.0 <= point.raw_prob <= 1.0
        assert point.label in (0, 1)
        assert math.isfinite(point.forward_return)
        assert point.ts


def test_calibration_split_isolates_fit_from_eval() -> None:
    points = [
        OosPoint(ts=f"2026-01-{i:02d}T00:00:00+00:00", raw_prob=0.5 + 0.4 * (i % 2),
                 label=i % 2, forward_return=0.01, regime="ranging")
        for i in range(1, 61)
    ]
    report = calibrate_and_evaluate(points, calibration_frac=0.4)
    assert report.samples > 0
    assert report.calibration_samples > 0
    assert report.evaluation_samples > 0
    assert report.brier_score >= 0.0
    assert all(bin["count"] >= 0 for bin in report.reliability_bins)


def test_measured_edge_math_and_direction_split() -> None:
    points = [
        OosPoint(ts="2026-01-01T00:00:00+00:00", raw_prob=0.9, label=1, forward_return=0.01, regime="ranging"),
        OosPoint(ts="2026-01-02T00:00:00+00:00", raw_prob=0.9, label=1, forward_return=0.02, regime="ranging"),
        OosPoint(ts="2026-01-03T00:00:00+00:00", raw_prob=0.1, label=0, forward_return=-0.01, regime="ranging"),
        OosPoint(ts="2026-01-04T00:00:00+00:00", raw_prob=0.1, label=0, forward_return=-0.02, regime="ranging"),
    ]
    edge = compute_measured_edge(points, cost_bps=5.0, min_samples=2)
    assert edge["long"]["edge_bps"] == pytest.approx(150.0 - 5.0)  # mean(100+200)-5
    assert edge["short"]["edge_bps"] == pytest.approx(150.0 - 5.0)  # mean(-(-100-200))-5
    assert edge["long"]["sample_count"] == 2
    assert edge["short"]["sample_count"] == 2
    assert "confidence_interval" in edge["long"]


def test_conservative_tca_marks_estimates_and_derives_min_edge() -> None:
    tca = conservative_tca(notional_usdt=5.28, funding_rate=0.0001)
    assert tca["components"]["fee_bps"] > 0
    assert tca["components"]["spread_bps"] > 0
    assert tca["components"]["slippage_bps"] > 0
    assert tca["components"]["funding_bps"] >= 0
    assert tca["provenance"]["type"] == "conservative_estimate"
    assert tca["conservative_total_cost_bps"] >= sum(
        v for k, v in tca["components"].items() if k.endswith("_bps")
    )
    assert tca["min_edge_bps"] >= tca["conservative_total_cost_bps"]


def test_insufficient_samples_fails_closed() -> None:
    edge = compute_measured_edge([], cost_bps=5.0, min_samples=10, min_edge_bps=22.0)
    assert edge["long"]["edge_bps"] is None
    assert edge["short"]["edge_bps"] is None


def test_edge_stats_certifies_only_ci_lower_ge_min_edge() -> None:
    assert _edge_stats([21.9], cost_bps=0.0, min_samples=1, min_edge_bps=22.0)["certified"] is False
    assert _edge_stats([22.0], cost_bps=0.0, min_samples=1, min_edge_bps=22.0)["certified"] is True
    assert _edge_stats([0.1], cost_bps=0.0, min_samples=1, min_edge_bps=22.0)["certified"] is False
    assert _edge_stats([-1.0], cost_bps=0.0, min_samples=1, min_edge_bps=22.0)["certified"] is False


def test_edge_stats_positive_edge_below_min_is_not_certified() -> None:
    # Two returns produce positive edge but a wide CI whose lower bound is < 22.
    report = _edge_stats([90.0, 10.0], cost_bps=0.0, min_samples=2, min_edge_bps=22.0)
    assert report["edge_bps"] > 0.0
    assert report["confidence_interval"]["low"] < 22.0
    assert report["certified"] is False


def test_train_final_artifact_produces_model_and_window() -> None:
    bars = _bars(300)
    model, window = train_final_artifact(
        bars, horizon=6, min_train_samples=60, purge_gap=26, classifier_cls=None
    )
    assert model is not None
    assert window["train_end"] > 60
    assert window["train_end"] <= len(bars) - 6 - 1
    assert window["feature_set"] == "ohlcv"
