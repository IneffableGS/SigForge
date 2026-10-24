from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.artifact import joint_artifact_path_for, save_artifact
from sigforge.layer2_forecast.training.calibration import brier_score, compute_calibration
from sigforge.layer2_forecast.training.calibrator import (
    CalibratedClassifier,
    IsotonicCalibrator,
    expanding_calibrated,
)
from sigforge.layer2_forecast.training.dataset import FeatureSet, TrainingRow, build_training_rows, feature_names_for
from sigforge.layer2_forecast.training.extended_features import HORIZON_FEATURE_NAME
from sigforge.layer2_forecast.training.ohlcv_features import features_vector
from sigforge.layer2_forecast.training.trainer import TrainConfig, TrainResult, _create_classifier, _regime_metrics


@dataclass
class JointTrainResult:
    symbol: str
    horizons: list[int]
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
    per_horizon_metrics: dict[int, dict] = field(default_factory=dict)


def build_joint_stacked_rows(
    bars: list[OHLCVBar],
    horizons: list[int],
    *,
    min_bars: int = 40,
    direction_threshold: float = 0.001,
    feature_set: FeatureSet = "extended",
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
    horizon_norm_divisor: float = 48.0,
) -> list[TrainingRow]:
    """Stack training rows across horizons with shared features + horizon_norm."""
    stacked: list[TrainingRow] = []
    for horizon in sorted(horizons):
        rows = build_training_rows(
            bars,
            horizon=horizon,
            min_bars=min_bars,
            direction_threshold=direction_threshold,
            feature_set=feature_set,
            funding_rates=funding_rates,
            open_interest=open_interest,
        )
        for row in rows:
            features = dict(row.features)
            features[HORIZON_FEATURE_NAME] = horizon / horizon_norm_divisor
            stacked.append(
                TrainingRow(
                    bar_index=row.bar_index,
                    features=features,
                    label=row.label,
                    forward_return=row.forward_return,
                    regime=row.regime,
                    horizon=horizon,
                )
            )
    stacked.sort(key=lambda r: (r.bar_index, r.features[HORIZON_FEATURE_NAME]))
    return stacked


class JointDirectionTrainer:
    """Single classifier trained on stacked multi-horizon samples (horizon as feature)."""

    def train_joint(
        self,
        symbol: str,
        bars: list[OHLCVBar],
        horizons: list[int],
        config: TrainConfig,
        *,
        artifact_dir: str | Path = "data/models",
        funding_rates: list[float] | None = None,
        open_interest: list[float] | None = None,
    ) -> JointTrainResult:
        if not horizons:
            raise ValueError("horizons required for joint training")

        rows = build_joint_stacked_rows(
            bars,
            horizons,
            min_bars=config.min_bars,
            direction_threshold=config.direction_threshold,
            feature_set=config.feature_set,
            funding_rates=funding_rates,
            open_interest=open_interest,
        )
        if len(rows) < config.min_train_samples + 1:
            raise ValueError(
                f"insufficient joint samples: got {len(rows)}, need > {config.min_train_samples}"
            )

        from sigforge.layer2_forecast.training.extended_features import JOINT_FEATURE_NAMES

        if config.feature_set == "extended":
            names = list(JOINT_FEATURE_NAMES)
            if config.graph_features:
                from sigforge.layer2_graph.features import GRAPH_ML_FEATURE_NAMES

                names.extend(GRAPH_ML_FEATURE_NAMES)
        else:
            names = list(feature_names_for(config.feature_set, graph_features=config.graph_features))
            names.append(HORIZON_FEATURE_NAME)

        oos_true: list[int] = []
        oos_prob: list[float] = []
        oos_prob_raw: list[float] = []
        oos_regimes: list[str] = []
        oos_horizons: list[float] = []
        train_count = 0

        start = config.min_train_samples
        for i in range(start, len(rows), config.step):
            test_row = rows[i]
            # Only labels realized by the test bar (bar_index + horizon <= test bar).
            train_rows = [r for r in rows[:i] if r.bar_index + r.horizon <= test_row.bar_index]
            if len(train_rows) < config.min_train_samples:
                continue
            model, _ = _fit_rows(train_rows, config, names)
            prob_raw = _predict_proba_up(model, test_row, names)
            oos_true.append(test_row.label)
            oos_prob_raw.append(prob_raw)
            oos_prob.append(prob_raw)
            oos_regimes.append(test_row.regime)
            oos_horizons.append(test_row.features[HORIZON_FEATURE_NAME])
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
        per_horizon = _per_horizon_metrics(oos_true, oos_prob, oos_horizons, horizons, config)

        final_classifier, _ = _fit_rows(rows, config, names)
        wrapped = CalibratedClassifier(classifier=final_classifier, calibrator=calibrator)

        path = joint_artifact_path_for(artifact_dir, symbol)
        save_artifact(
            path,
            model=wrapped,
            feature_names=names,
            calibrator=calibrator,
            config_fingerprint=config.config_fingerprint or None,
            metadata={
                "symbol": symbol,
                "horizons": horizons,
                "horizon": int(horizons[0]),
                "joint": True,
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
                "per_horizon_metrics": per_horizon,
            },
        )

        return JointTrainResult(
            symbol=symbol,
            horizons=horizons,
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
            per_horizon_metrics=per_horizon,
        )


def _fit_rows(rows: list[TrainingRow], config: TrainConfig, names: list[str]):
    x = [features_vector(r.features, names) for r in rows]
    y = [r.label for r in rows]
    model = _create_classifier(config.backend)
    model.fit(x, y)
    return model, None


def _predict_proba_up(model, row: TrainingRow, names: list[str]) -> float:
    vec = [features_vector(row.features, names)]
    proba = model.predict_proba(vec)[0]
    if len(proba) == 1:
        return float(proba[0])
    return float(proba[1])


def _per_horizon_metrics(
    y_true: list[int],
    y_prob: list[float],
    horizon_norms: list[float],
    horizons: list[int],
    config: TrainConfig,
) -> dict[int, dict]:
    divisor = 48.0
    result: dict[int, dict] = {}
    for h in horizons:
        target = h / divisor
        pairs = [
            (yt, prob)
            for yt, prob, hn in zip(y_true, y_prob, horizon_norms, strict=True)
            if abs(hn - target) < 1e-9
        ]
        if not pairs:
            continue
        correct = sum(int((p > 0.5) == yt) for yt, p in pairs)
        result[h] = {
            "samples": len(pairs),
            "direction_accuracy": correct / len(pairs),
            "brier_score": brier_score([yt for yt, _ in pairs], [p for _, p in pairs]),
        }
    return result
