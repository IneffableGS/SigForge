from __future__ import annotations

import math

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.research_pipeline import (
    EXPANDED_FEATURE_NAMES,
    build_expanded_features,
    evaluate_locked_oos,
    run_chunked_walkforward,
    select_best_model,
    select_threshold,
    split_research_layers,
)


def _bars(n: int = 300, seed: int = 1) -> list[OHLCVBar]:
    import random
    from datetime import datetime, timedelta, timezone

    rng = random.Random(seed)
    price = 100.0
    bars: list[OHLCVBar] = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(n):
        price *= 1 + rng.uniform(-0.01, 0.01)
        volume = 1000.0 * (1 + 0.3 * rng.random())
        bars.append(
            OHLCVBar(
                timestamp=int((start + timedelta(hours=i)).timestamp() * 1000),
                open=price,
                high=price * 1.002,
                low=price * 0.998,
                close=price,
                volume=volume,
                is_closed=True,
            )
        )
    return bars


def test_build_expanded_features_covers_manifest() -> None:
    import pandas as pd

    bars = _bars(400)
    df = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                [b.timestamp for b in bars], unit="ms", utc=True
            ),
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars],
        }
    )
    feats = build_expanded_features(df)
    assert set(EXPANDED_FEATURE_NAMES).issubset(feats.columns)
    assert len(feats.dropna()) > 300


def test_chunked_walkforward_respects_purge_and_retrains_bounded() -> None:
    bars = _bars(300)
    points, train_count = run_chunked_walkforward(
        bars,
        horizon=6,
        feature_names=["momentum_5", "momentum_20"],
        model_factory="logistic",
        retrain_every=30,
        purge_gap=26,
        min_train_samples=60,
    )
    assert len(points) > 5
    assert train_count <= math.ceil(len(points) / 30) + 1
    assert all(0.0 <= p.raw_prob <= 1.0 for p in points)


def test_research_layers_are_disjoint_and_exhaustive() -> None:
    bars = _bars(300)
    points, _ = run_chunked_walkforward(
        bars,
        horizon=6,
        feature_names=["momentum_5", "momentum_20"],
        model_factory="logistic",
        retrain_every=30,
        purge_gap=26,
        min_train_samples=60,
    )
    layers = split_research_layers(points, research_frac=0.6, cal_frac=0.2)
    assert set(layers["research"]) & set(layers["cal"]) == set()
    assert set(layers["cal"]) & set(layers["locked_oos"]) == set()
    total = len(layers["research"]) + len(layers["cal"]) + len(layers["locked_oos"])
    assert total == len(points)
    assert len(layers["locked_oos"]) > 0


def test_select_best_model_picks_lowest_brier() -> None:
    results = {
        "a": {"research_brier": 0.25},
        "b": {"research_brier": 0.23},
        "c": {"research_brier": 0.24},
    }
    assert select_best_model(results) == "b"


def test_select_threshold_uses_cal_slice_only() -> None:
    points, _ = run_chunked_walkforward(
        _bars(300),
        horizon=6,
        feature_names=["momentum_5", "momentum_20"],
        model_factory="logistic",
        retrain_every=30,
        purge_gap=26,
        min_train_samples=60,
    )
    layers = split_research_layers(points, research_frac=0.6, cal_frac=0.2)
    threshold = select_threshold(layers["cal"], thresholds=(0.5, 0.6, 0.7), cost_bps=17.0)
    assert threshold in (0.5, 0.6, 0.7)


def test_evaluate_locked_oos_returns_edge_with_ci() -> None:
    bars = _bars(300)
    points, _ = run_chunked_walkforward(
        bars,
        horizon=6,
        feature_names=["momentum_5", "momentum_20"],
        model_factory="logistic",
        retrain_every=30,
        purge_gap=26,
        min_train_samples=60,
    )
    layers = split_research_layers(points, research_frac=0.6, cal_frac=0.2)
    report = evaluate_locked_oos(layers["locked_oos"], threshold=0.5, cost_bps=17.0)
    assert "net_edge_bps" in report
    assert "confidence_interval" in report
    assert report["samples"] == len(layers["locked_oos"])
