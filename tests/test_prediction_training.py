"""Tests for L2 Prediction Engine Phase 1 training pipeline."""

from __future__ import annotations

import json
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


def test_extract_ohlcv_features_uptrend_has_positive_momentum():
    from sigforge.layer2_forecast.training.ohlcv_features import OHLCV_FEATURE_NAMES, extract_ohlcv_features

    feats = extract_ohlcv_features(_bars_trending(up=True, count=30))
    assert set(feats.keys()) == set(OHLCV_FEATURE_NAMES)
    assert feats["momentum_5"] > 0
    assert feats["momentum_20"] > 0


def test_extract_ohlcv_features_empty_returns_zeros():
    from sigforge.layer2_forecast.training.ohlcv_features import OHLCV_FEATURE_NAMES, extract_ohlcv_features

    feats = extract_ohlcv_features([])
    assert feats == {name: 0.0 for name in OHLCV_FEATURE_NAMES}


def test_direction_label_threshold():
    from sigforge.layer2_forecast.training.labels import direction_label

    assert direction_label(0.002) == 1
    assert direction_label(-0.002) == 0
    assert direction_label(0.0005) == 0


def test_forward_return_computation():
    from sigforge.layer2_forecast.training.labels import forward_return

    bars = _bars_trending(count=50)
    ret = forward_return(bars, index=10, horizon=5)
    entry = bars[10].close
    exit_price = bars[15].close
    assert ret == pytest.approx((exit_price - entry) / entry)


def test_build_training_rows_count():
    from sigforge.layer2_forecast.training.dataset import build_training_rows

    bars = _bars_trending(count=80)
    rows = build_training_rows(bars, horizon=6, min_bars=30)
    assert len(rows) > 0
    assert rows[0].bar_index >= 30
    assert rows[0].label in (0, 1)
    assert "momentum_5" in rows[0].features


def test_brier_score_perfect():
    from sigforge.layer2_forecast.training.calibration import brier_score

    y_true = [1, 0, 1, 0]
    y_prob = [1.0, 0.0, 1.0, 0.0]
    assert brier_score(y_true, y_prob) == pytest.approx(0.0)


def test_brier_score_random_is_high():
    from sigforge.layer2_forecast.training.calibration import brier_score

    y_true = [1, 0, 1, 0]
    y_prob = [0.5, 0.5, 0.5, 0.5]
    assert brier_score(y_true, y_prob) == pytest.approx(0.25)


def test_reliability_bins():
    from sigforge.layer2_forecast.training.calibration import reliability_bins

    y_true = [1, 1, 0, 0]
    y_prob = [0.9, 0.8, 0.2, 0.1]
    bins = reliability_bins(y_true, y_prob, n_bins=2)
    assert len(bins) == 2
    assert bins[0]["count"] + bins[1]["count"] == 4


def test_artifact_roundtrip(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sklearn.ensemble import HistGradientBoostingClassifier

    from sigforge.layer2_forecast.training.artifact import artifact_path_for, load_artifact, save_artifact

    model = HistGradientBoostingClassifier(max_iter=10, random_state=42)
    model.fit([[0.1, 0.2], [0.3, 0.4]], [0, 1])
    path = artifact_path_for(tmp_path, "BTC/USDT", horizon=12)
    save_artifact(
        path,
        model=model,
        feature_names=["a", "b"],
        metadata={"symbol": "BTC/USDT", "horizon": 12},
    )
    loaded = load_artifact(path)
    assert loaded.feature_names == ["a", "b"]
    assert loaded.metadata["symbol"] == "BTC/USDT"
    assert loaded.model.predict_proba([[0.1, 0.2]]).shape == (1, 2)


@pytest.mark.parametrize("backend", ["sklearn"])
def test_direction_trainer_walkforward(tmp_path: Path, backend: str):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    bars = _bars_trending(count=150)
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        "BTC/USDT",
        bars,
        TrainConfig(horizon=6, min_bars=30, min_train_samples=40, step=8, backend=backend),
        artifact_dir=tmp_path,
    )
    assert result.train_samples > 0
    assert result.oos_samples > 0
    assert result.artifact_path
    assert Path(result.artifact_path).exists()
    assert result.feature_names
    assert result.brier_score is not None


@pytest.mark.asyncio
async def test_ml_direction_predict_after_train(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    bars = _bars_trending(count=150)
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        "BTC/USDT",
        bars,
        TrainConfig(horizon=6, min_bars=30, min_train_samples=40, step=8),
        artifact_dir=tmp_path,
    )
    model = MLDirectionForecastModel(result.artifact_path)
    snapshot = MarketSnapshot(symbol="BTC/USDT", ohlcv=bars)
    raw = await model.predict(snapshot, horizon=6)
    assert raw.model_id == "ml-direction"
    assert 0.0 <= raw.direction_prob <= 1.0
    assert raw.trend in {"up", "down", "flat"}
    assert raw.details.get("engine") == "ml-direction"


def test_calibration_report_to_dict():
    from sigforge.layer2_forecast.training.calibration import CalibrationReport, compute_calibration

    report = compute_calibration([1, 0, 1], [0.9, 0.1, 0.8])
    payload = report.to_dict()
    assert "brier_score" in payload
    assert "reliability_bins" in payload
    assert isinstance(payload["reliability_bins"], list)
