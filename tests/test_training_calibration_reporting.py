"""Reported calibrated metrics must be out-of-sample.

The deployment calibrator is fitted on all OOS points, so scoring those same
points with it reuses each point's own label. Reported probabilities come from a
calibrator fitted only on earlier OOS points.
"""

from sigforge.layer2_forecast.training import trainer
from sigforge.layer2_forecast.training.dataset import TrainingRow, feature_names_for
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig


class _VaryingProbClassifier:
    def fit(self, x, y):
        return self

    def predict_proba(self, vec):
        bar = int(vec[0][0])
        up = ((bar * 7) % 10) / 10 + 0.05
        return [[1.0 - up, up]]


def _run(monkeypatch, tmp_path, flip_bar: int | None = None):
    names = feature_names_for("ohlcv")
    rows = []
    for bar in range(40, 400):
        label = (bar // 3) % 2
        if bar == flip_bar:
            label = 1 - label
        rows.append(TrainingRow(bar_index=bar, features={n: float(bar) for n in names},
                                label=label, forward_return=0.0, horizon=6))
    monkeypatch.setattr(trainer, "build_training_rows", lambda *a, **k: rows)
    monkeypatch.setattr(trainer, "_create_classifier", lambda *a, **k: _VaryingProbClassifier())
    monkeypatch.setattr(trainer, "save_artifact", lambda *a, **k: None)
    config = TrainConfig(horizon=6, min_train_samples=60, step=6, backend="sklearn", calibrate=True)
    return DirectionTrainer().train_walkforward("BTC/USDT", [], config, artifact_dir=tmp_path)


def test_reported_probability_does_not_use_the_points_own_label(monkeypatch, tmp_path):
    base = _run(monkeypatch, tmp_path)
    last = base.oos_predictions[-1]
    flipped = _run(monkeypatch, tmp_path, flip_bar=last["bar_index"])
    assert flipped.oos_predictions[-1]["label"] != last["label"]
    assert flipped.oos_predictions[-1]["prob_up"] == last["prob_up"]


def test_first_points_without_calibration_history_keep_raw_probabilities(monkeypatch, tmp_path):
    result = _run(monkeypatch, tmp_path)
    first = result.oos_predictions[0]
    assert first["prob_up"] == ((first["bar_index"] * 7) % 10) / 10 + 0.05
