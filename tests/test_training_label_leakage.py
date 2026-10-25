"""Walk-forward training must only use labels that are realized by the test bar.

Row j's label is the return over bars j..j+horizon, so at prediction time for the
test bar t it exists only when j + horizon <= t. A spy classifier records which
rows each OOS fit trained on (every feature value equals the row's bar index).
"""

import pytest

from sigforge.layer2_forecast.training import multi_horizon_trainer, trainer
from sigforge.layer2_forecast.training.dataset import TrainingRow, feature_names_for
from sigforge.layer2_forecast.training.extended_features import HORIZON_FEATURE_NAME
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

_FITS: list[list[tuple[float, float]]] = []
_PREDICTIONS: list[float] = []


class _SpyClassifier:
    def __init__(self, horizon_column: int | None) -> None:
        self._horizon_column = horizon_column

    def fit(self, x, y):
        col = self._horizon_column
        _FITS.append([(row[0], row[col] if col is not None else 0.0) for row in x])
        return self

    def predict_proba(self, vec):
        _PREDICTIONS.append(vec[0][0])
        return [[0.5, 0.5]]


@pytest.fixture(autouse=True)
def _reset_spy():
    _FITS.clear()
    _PREDICTIONS.clear()


def _row(bar: int, names: list[str], horizon: int, *, joint: bool) -> TrainingRow:
    features = {name: float(bar) for name in names}
    if joint:
        features[HORIZON_FEATURE_NAME] = horizon / 48.0
    return TrainingRow(
        bar_index=bar, features=features, label=bar % 2, forward_return=0.0, horizon=horizon
    )


def _oos_fits():
    # One fit per OOS prediction; the trainer's final full fit has no prediction.
    return list(zip(_FITS, _PREDICTIONS, strict=False))


def test_single_horizon_walkforward_trains_only_on_realized_labels(monkeypatch, tmp_path):
    horizon = 12
    names = feature_names_for("ohlcv")
    rows = [_row(bar, names, horizon, joint=False) for bar in range(40, 240)]
    monkeypatch.setattr(trainer, "build_training_rows", lambda *a, **k: rows)
    monkeypatch.setattr(trainer, "_create_classifier", lambda *a, **k: _SpyClassifier(None))
    monkeypatch.setattr(trainer, "save_artifact", lambda *a, **k: None)

    config = TrainConfig(horizon=horizon, min_train_samples=60, step=6, backend="sklearn")
    DirectionTrainer().train_walkforward("BTC/USDT", [], config, artifact_dir=tmp_path)

    fits = _oos_fits()
    assert fits
    for train, test_bar in fits:
        assert max(bar for bar, _ in train) + horizon <= test_bar


def test_joint_walkforward_trains_only_on_realized_labels(monkeypatch, tmp_path):
    horizons = [6, 24]
    names = feature_names_for("ohlcv") + [HORIZON_FEATURE_NAME]
    rows = [
        _row(bar, names[:-1], h, joint=True) for bar in range(40, 240) for h in horizons
    ]
    monkeypatch.setattr(multi_horizon_trainer, "build_joint_stacked_rows", lambda *a, **k: rows)
    monkeypatch.setattr(
        multi_horizon_trainer, "_create_classifier", lambda *a, **k: _SpyClassifier(len(names) - 1)
    )
    monkeypatch.setattr(multi_horizon_trainer, "save_artifact", lambda *a, **k: None)

    config = TrainConfig(horizon=6, min_train_samples=60, step=6, backend="sklearn")
    multi_horizon_trainer.JointDirectionTrainer().train_joint(
        "BTC/USDT", [], horizons, config, artifact_dir=tmp_path
    )

    fits = _oos_fits()
    assert fits
    for train, test_bar in fits:
        for bar, horizon_norm in train:
            assert bar + round(horizon_norm * 48.0) <= test_bar


def test_train_result_exposes_per_point_oos_predictions(monkeypatch, tmp_path):
    horizon = 12
    names = feature_names_for("ohlcv")
    rows = [_row(bar, names, horizon, joint=False) for bar in range(40, 240)]
    monkeypatch.setattr(trainer, "build_training_rows", lambda *a, **k: rows)
    monkeypatch.setattr(trainer, "_create_classifier", lambda *a, **k: _SpyClassifier(None))
    monkeypatch.setattr(trainer, "save_artifact", lambda *a, **k: None)

    config = TrainConfig(horizon=horizon, min_train_samples=60, step=6, backend="sklearn")
    result = DirectionTrainer().train_walkforward("BTC/USDT", [], config, artifact_dir=tmp_path)

    points = result.oos_predictions
    assert len(points) == result.oos_samples > 0
    assert [p["bar_index"] for p in points] == sorted(_PREDICTIONS)
    by_bar = {r.bar_index: r for r in rows}
    for p in points:
        assert p["label"] == by_bar[p["bar_index"]].label
        assert p["prob_up"] == 0.5
