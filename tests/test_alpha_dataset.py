from __future__ import annotations

import pandas as pd
import pytest

from sigforge.layer7_evolution.alpha.dataset import (
    build_features,
    build_labels,
    build_samples,
    load_normalized_ohlcv,
    dataset_capacity,
)


def _ohlcv(n: int = 100, start_price: float = 100.0) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC")
    closes = [start_price * (1 + 0.001 * i) for i in range(n)]
    return pd.DataFrame(
        {
            "timestamp_utc": ts,
            "open": closes,
            "high": [c * 1.002 for c in closes],
            "low": [c * 0.998 for c in closes],
            "close": closes,
            "volume": [1000.0] * n,
            "quote_volume": [100000.0] * n,
            "trade_count": [100] * n,
        }
    )


def test_load_normalized_rejects_gaps(tmp_path) -> None:
    df = _ohlcv(100)
    df = df.drop(df.index[50])  # create a gap
    df.to_csv(tmp_path / "klines_1h.csv", index=False)
    with pytest.raises(ValueError, match="gap"):
        load_normalized_ohlcv(tmp_path)


def test_load_normalized_accepts_continuous(tmp_path) -> None:
    _ohlcv(100).to_csv(tmp_path / "klines_1h.csv", index=False)
    out = load_normalized_ohlcv(tmp_path)
    assert len(out) == 100
    assert out["timestamp_utc"].is_monotonic_increasing


def test_build_features_creates_ohlcv_contract() -> None:
    feats = build_features(_ohlcv(120), lookback=20)
    expected = {
        "momentum_5",
        "momentum_20",
        "volatility",
        "rsi_14",
        "volume_change",
        "hl_range",
    }
    assert expected.issubset(feats.columns)
    assert feats.dropna().index.min() >= 20  # lookback warm-up


def test_build_labels_forward_return_and_direction() -> None:
    labels = build_labels(_ohlcv(100), horizons=(6,), threshold=0.001)
    assert "forward_return_6" in labels.columns
    assert "direction_label_6" in labels.columns
    # last usable label index = n - 1 - horizon
    assert labels["forward_return_6"].dropna().index.max() == 100 - 1 - 6
    assert set(labels["direction_label_6"].dropna().unique()).issubset({-1, 0, 1})


def test_build_samples_aligns_feature_and_label_without_leakage() -> None:
    feats = build_features(_ohlcv(200), lookback=20)
    labels = build_labels(_ohlcv(200), horizons=(6,), threshold=0.001)
    samples = build_samples(feats, labels, horizon=6)
    # feature window ends at sample time; label is forward (t, t+6]
    assert samples["ts"].is_monotonic_increasing
    first = samples.iloc[0]
    assert first["forward_return_6"] == pytest.approx(
        first["_close_future"] / first["_close_now"] - 1
    )


def test_dataset_capacity_reports_raw_usable_independent_oos() -> None:
    df = _ohlcv(5000)
    feats = build_features(df, lookback=20)
    labels = build_labels(df, horizons=(6, 12, 24), threshold=0.001)
    samples = build_samples(feats, labels, horizon=6)
    capacity = dataset_capacity(
        samples,
        horizon=6,
        feature_lookback=20,
        sampling_interval=6,
        purge_bars=26,
        embargo_bars=6,
        fractions=(0.6, 0.2, 0.2),
    )
    assert capacity["raw_samples"] > 0
    assert capacity["independent_samples"] <= capacity["raw_samples"]
    assert capacity["oos"] <= capacity["independent_samples"]
    assert capacity["long"] + capacity["short"] + capacity["neutral"] == capacity[
        "independent_samples"
    ]
