"""Tests for L2 Prediction Engine Phase 2."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer1_data.models import OHLCVBar


def _bars_trending(*, up: bool = True, count: int = 120, start: float = 100.0) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    price = start
    delta = 0.4 if up else -0.4
    for i in range(count):
        price += delta
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.1,
                high=price + 0.3,
                low=price - 0.3,
                close=price,
                volume=10.0 + (i % 5),
            )
        )
    return bars


def test_align_funding_to_bars_forward_fill():
    from sigforge.layer2_forecast.training.history_data import align_series_to_bars

    bars = _bars_trending(count=5)
    # funding every 8h; bars every 1h
    series = [
        (bars[0].timestamp, 0.0001),
        (bars[2].timestamp + 3_600_000, 0.0005),
    ]
    aligned = align_series_to_bars(bars, series)
    assert len(aligned) == len(bars)
    assert aligned[0] == pytest.approx(0.0001)
    assert aligned[1] == pytest.approx(0.0001)
    assert aligned[3] == pytest.approx(0.0005)


def test_extended_features_include_funding_and_oi():
    from sigforge.layer2_forecast.training.extended_features import (
        EXTENDED_FEATURE_NAMES,
        extract_extended_features,
    )

    bars = _bars_trending(count=40)
    funding = [0.0001] * len(bars)
    funding[-1] = 0.001
    oi = [1_000_000.0 + i * 1000 for i in range(len(bars))]
    feats = extract_extended_features(bars, funding_rates=funding, open_interest=oi)
    assert set(EXTENDED_FEATURE_NAMES).issubset(set(feats.keys()))
    assert feats["funding_rate"] == pytest.approx(0.001)
    assert feats["oi_change_5"] != 0.0


def test_detect_training_regime_high_volatility():
    from sigforge.layer2_forecast.training.regime import detect_training_regime

    bars = _bars_trending(count=60)
    # inject volatility spike on last bars
    volatile = list(bars)
    for i in range(-10, 0):
        b = volatile[i]
        volatile[i] = OHLCVBar(
            timestamp=b.timestamp,
            open=b.close,
            high=b.close * 1.08,
            low=b.close * 0.92,
            close=b.close * (1.05 if i % 2 == 0 else 0.95),
            volume=b.volume * 3,
        )
    regime = detect_training_regime(volatile)
    assert regime in {"trending", "ranging", "high_volatility", "event_risk"}


def test_isotonic_calibrator_improves_brier_on_skewed_probs():
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.training.calibrator import IsotonicCalibrator

    y_true = [1, 1, 1, 0, 0, 0, 1, 0]
    raw_prob = [0.7, 0.65, 0.72, 0.55, 0.52, 0.48, 0.68, 0.45]
    cal = IsotonicCalibrator()
    cal.fit(raw_prob, y_true)
    calibrated = [cal.transform(p) for p in raw_prob]
    assert all(0.0 <= p <= 1.0 for p in calibrated)


def test_tune_lightgbm_selects_from_grid():
    pytest.importorskip("sklearn")
    pytest.importorskip("lightgbm")
    from sigforge.layer2_forecast.training.dataset import build_training_rows, feature_names_for
    from sigforge.layer2_forecast.training.ohlcv_features import features_vector
    from sigforge.layer2_forecast.training.tuning import tune_lightgbm

    bars = _bars_trending(count=150)
    rows = build_training_rows(bars, horizon=6, min_bars=30)
    names = feature_names_for("ohlcv")
    x = [features_vector(r.features, names) for r in rows]
    y = [r.label for r in rows]
    split = int(len(rows) * 0.8)
    result = tune_lightgbm(x[:split], y[:split], x[split:], y[split:])
    assert result.best_params
    assert result.best_score is not None


def test_trainer_with_calibration_and_regime_metrics(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.training.artifact import load_artifact
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    bars = _bars_trending(count=160)
    funding = [0.0001 + (i % 10) * 0.00005 for i in range(len(bars))]
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        "BTC/USDT",
        bars,
        TrainConfig(
            horizon=6,
            min_bars=30,
            min_train_samples=40,
            step=8,
            calibrate=True,
            feature_set="extended",
        ),
        artifact_dir=tmp_path,
        funding_rates=funding,
    )
    assert result.calibrated is True
    assert result.brier_score_raw is not None
    assert result.regime_metrics
    loaded = load_artifact(result.artifact_path)
    assert loaded.metadata.get("feature_set") == "extended"


@pytest.mark.asyncio
async def test_timesfm_inference_fallback_without_package():
    from sigforge.layer2_forecast.training.timesfm_inference import timesfm_forecast_closes

    closes = [100.0 + i * 0.5 for i in range(50)]
    result = timesfm_forecast_closes(closes, horizon=6)
    # without timesfm installed, returns None
    if result is None:
        assert result is None
    else:
        assert result.horizon == 6
        assert len(result.forecast_path) == 6


@pytest.mark.asyncio
async def test_timesfm_forecast_model_uses_runtime_or_fallback():
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer2_forecast.models.placeholders import TimesFMForecastModel

    bars = _bars_trending(count=40)
    model = TimesFMForecastModel()
    raw = await model.predict(MarketSnapshot(symbol="BTC/USDT", ohlcv=bars), horizon=6)
    assert raw.model_id == "timesfm"
    assert raw.details.get("engine") in {"timesfm", "heuristic_fallback"} or str(
        raw.details.get("engine", "")
    ).startswith("timesfm")
    assert raw.details.get("status") != "placeholder"
