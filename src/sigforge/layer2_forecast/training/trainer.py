from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.artifact import artifact_path_for, save_artifact
from sigforge.layer2_forecast.training.calibration import brier_score, compute_calibration
from sigforge.layer2_forecast.training.calibrator import (
    CalibratedClassifier,
    IsotonicCalibrator,
    expanding_calibrated,
)
from sigforge.layer2_forecast.training.dataset import FeatureSet, TrainingRow, build_training_rows, feature_names_for
from sigforge.layer2_forecast.training.ohlcv_features import features_vector
from sigforge.layer2_forecast.training.purged_cv import walkforward_oos_indices
from sigforge.layer2_forecast.training.tuning import tune_lightgbm


@dataclass
class TrainConfig:
    horizon: int = 12
    min_bars: int = 40
    min_train_samples: int = 60
    step: int = 6
    direction_threshold: float = 0.001
    backend: Literal["sklearn", "lightgbm"] = "sklearn"
    feature_set: FeatureSet = "ohlcv"
    calibrate: bool = False
    tune: bool = False
    purge_gap: int = 0
    embargo_pct: float = 0.0
    graph_features: bool = False
    # Sprint 10: deterministic training-provenance stamp (model_id derives from
    # symbol + horizon + this fingerprint); empty disables the stamp (legacy).
    config_fingerprint: str = ""


@dataclass
class TrainResult:
    symbol: str
    horizon: int
    train_samples: int
    oos_samples: int
    direction_accuracy: float | None
    brier_score: float | None
    calibration_bins: list[dict] = field(default_factory=list)
    artifact_path: str = ""
    feature_names: list[str] = field(default_factory=list)
    backend: str = "sklearn"
    calibrated: bool = False
    brier_score_raw: float | None = None
    regime_metrics: dict[str, dict] = field(default_factory=dict)
    best_params: dict | None = None
    # One entry per OOS point: bar_index, label, prob_up (calibrated when enabled).
    oos_predictions: list[dict] = field(default_factory=list)


class DirectionTrainer:
    def train_walkforward(
        self,
        symbol: str,
        bars: list[OHLCVBar],
        config: TrainConfig,
        *,
        artifact_dir: str | Path = "data/models",
        funding_rates: list[float] | None = None,
        open_interest: list[float] | None = None,
    ) -> TrainResult:
        rows = build_training_rows(
            bars,
            horizon=config.horizon,
            min_bars=config.min_bars,
            direction_threshold=config.direction_threshold,
            feature_set=config.feature_set,
            funding_rates=funding_rates,
            open_interest=open_interest,
        )
        if len(rows) < config.min_train_samples + 1:
            raise ValueError(
                f"insufficient samples: got {len(rows)}, need > {config.min_train_samples}"
            )

        names = feature_names_for(config.feature_set, graph_features=config.graph_features)
        oos_true: list[int] = []
        oos_prob: list[float] = []
        oos_prob_raw: list[float] = []
        oos_regimes: list[str] = []
        oos_bars: list[int] = []
        train_count = 0
        best_params: dict | None = None

        # Row j's label is realized at bar j + horizon, so the purge is at least the
        # horizon: a shorter one trains on labels that do not exist yet at the test bar.
        purge_gap = max(config.purge_gap, config.horizon)
        wf_pairs = walkforward_oos_indices(
            len(rows),
            min_train_samples=config.min_train_samples,
            step=config.step,
            purge_gap=purge_gap,
            embargo_pct=config.embargo_pct,
        )
        for train_end, test_i in wf_pairs:
            train_rows = rows[:train_end]
            test_row = rows[test_i]
            model, params = self._fit(train_rows, config, names)
            if params:
                best_params = params
            prob_raw = self._predict_proba_up(model, test_row, names)
            oos_true.append(test_row.label)
            oos_prob_raw.append(prob_raw)
            oos_prob.append(prob_raw)
            oos_regimes.append(test_row.regime)
            oos_bars.append(test_row.bar_index)
            train_count = len(train_rows)

        brier_raw = brier_score(oos_true, oos_prob_raw) if oos_true else None
        calibrator: IsotonicCalibrator | None = None
        if config.calibrate and oos_true:
            calibrator = IsotonicCalibrator().fit(oos_prob_raw, oos_true)
            # Report with a calibrator that never saw the scored point's label.
            oos_prob = expanding_calibrated(oos_prob_raw, oos_true)

        calibration = compute_calibration(oos_true, oos_prob)
        accuracy = (
            sum(int(p > 0.5) == y for y, p in zip(oos_true, oos_prob, strict=True)) / len(oos_true)
            if oos_true
            else None
        )
        regime_metrics = _regime_metrics(oos_true, oos_prob, oos_regimes)

        final_classifier, final_params = self._fit(rows, config, names)
        if final_params:
            best_params = final_params
        wrapped = CalibratedClassifier(classifier=final_classifier, calibrator=calibrator)
        feature_means, feature_stds = _feature_stats(rows, names)

        path = artifact_path_for(artifact_dir, symbol, horizon=config.horizon)
        save_artifact(
            path,
            model=wrapped,
            feature_names=names,
            calibrator=calibrator,
            config_fingerprint=config.config_fingerprint or None,
            metadata={
                "symbol": symbol,
                "horizon": config.horizon,
                "trained_at": datetime.now(UTC).isoformat(),
                "backend": config.backend,
                "feature_set": config.feature_set,
                "direction_accuracy_oos": accuracy,
                "brier_score": calibration.brier_score,
                "brier_score_raw": brier_raw,
                "calibrated": config.calibrate and calibrator is not None,
                "train_samples": len(rows),
                "oos_samples": len(oos_true),
                "regime_metrics": regime_metrics,
                "best_params": best_params,
                "purge_gap": purge_gap,
                "embargo_pct": config.embargo_pct,
                "feature_means": feature_means,
                "feature_stds": feature_stds,
            },
        )

        return TrainResult(
            symbol=symbol,
            horizon=config.horizon,
            train_samples=train_count or len(rows),
            oos_samples=len(oos_true),
            direction_accuracy=accuracy,
            brier_score=calibration.brier_score,
            calibration_bins=calibration.reliability_bins,
            artifact_path=str(path),
            feature_names=names,
            backend=config.backend,
            calibrated=bool(config.calibrate and calibrator is not None),
            brier_score_raw=brier_raw,
            regime_metrics=regime_metrics,
            best_params=best_params,
            oos_predictions=[
                {"bar_index": bar, "label": label, "prob_up": prob}
                for bar, label, prob in zip(oos_bars, oos_true, oos_prob, strict=True)
            ],
        )

    def _fit(self, rows: list[TrainingRow], config: TrainConfig, names: list[str]):
        x = [features_vector(r.features, names) for r in rows]
        y = [r.label for r in rows]
        params = None
        if config.tune and config.backend == "lightgbm" and len(rows) >= 80:
            split = int(len(rows) * 0.8)
            tuned = tune_lightgbm(x[:split], y[:split], x[split:], y[split:])
            params = tuned.best_params
            model = _create_classifier(config.backend, params=params)
        else:
            model = _create_classifier(config.backend)
        model.fit(x, y)
        return model, params

    def _predict_proba_up(self, model, row: TrainingRow, names: list[str]) -> float:
        vec = [features_vector(row.features, names)]
        proba = model.predict_proba(vec)[0]
        if len(proba) == 1:
            return float(proba[0])
        return float(proba[1])


def _feature_stats(rows: list[TrainingRow], names: list[str]) -> tuple[dict[str, float], dict[str, float]]:
    if not rows:
        return {}, {}
    sums = {n: 0.0 for n in names}
    sq_sums = {n: 0.0 for n in names}
    count = len(rows)
    for row in rows:
        vec = features_vector(row.features, names)
        for i, name in enumerate(names):
            val = float(vec[i])
            sums[name] += val
            sq_sums[name] += val * val
    means = {n: sums[n] / count for n in names}
    stds: dict[str, float] = {}
    for n in names:
        var = max(sq_sums[n] / count - means[n] ** 2, 1e-12)
        stds[n] = var**0.5
    return means, stds


def _regime_metrics(
    y_true: list[int],
    y_prob: list[float],
    regimes: list[str],
) -> dict[str, dict]:
    buckets: dict[str, list[tuple[int, float]]] = {}
    for yt, prob, regime in zip(y_true, y_prob, regimes, strict=True):
        buckets.setdefault(regime, []).append((yt, prob))
    result: dict[str, dict] = {}
    for regime, pairs in buckets.items():
        correct = sum(int((p > 0.5) == yt) for yt, p in pairs)
        result[regime] = {
            "samples": len(pairs),
            "direction_accuracy": correct / len(pairs) if pairs else None,
            "brier_score": brier_score([yt for yt, _ in pairs], [p for _, p in pairs]),
        }
    return result


def _create_classifier(backend: str, *, params: dict | None = None):
    if backend == "lightgbm":
        try:
            import lightgbm as lgb
        except ImportError as exc:
            raise ImportError("lightgbm not installed; pip install sigforge[prediction]") from exc
        kwargs = params or {
            "n_estimators": 80,
            "max_depth": 4,
            "learning_rate": 0.08,
            "num_leaves": 31,
        }
        return lgb.LGBMClassifier(random_state=42, verbose=-1, **kwargs)
    try:
        from sklearn.ensemble import HistGradientBoostingClassifier
    except ImportError as exc:
        raise ImportError("scikit-learn not installed; pip install sigforge[prediction]") from exc
    return HistGradientBoostingClassifier(max_iter=80, max_depth=4, random_state=42)
