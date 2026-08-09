from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig, TrainResult


@dataclass
class RetrainRecommendation:
    should_retrain: bool
    reason: str
    evaluated: int
    direction_accuracy: float | None
    brier_score: float | None
    min_evaluated: int
    accuracy_threshold: float


@dataclass
class AutoRetrainResult:
    checked: RetrainRecommendation
    trained: bool
    train_result: TrainResult | None = None
    train_results: list[TrainResult] = field(default_factory=list)
    artifact_path: str | None = None
    reason: str = ""


def check_retrain_needed(
    store: ForecastStore,
    *,
    min_evaluated: int = 50,
    accuracy_threshold: float = 0.52,
    brier_threshold: float = 0.26,
) -> RetrainRecommendation:
    summary = store.accuracy_summary()
    evaluated = int(summary.get("total_evaluated") or 0)
    accuracy = summary.get("direction_accuracy")
    brier = _mean_brier(store)

    if evaluated < min_evaluated:
        return RetrainRecommendation(
            should_retrain=False,
            reason=f"insufficient evaluated forecasts ({evaluated} < {min_evaluated})",
            evaluated=evaluated,
            direction_accuracy=accuracy,
            brier_score=brier,
            min_evaluated=min_evaluated,
            accuracy_threshold=accuracy_threshold,
        )

    low_accuracy = accuracy is not None and accuracy < accuracy_threshold
    high_brier = brier is not None and brier > brier_threshold

    if low_accuracy and high_brier:
        reason = f"accuracy {accuracy:.1%} and brier {brier:.3f} below quality bar"
        should = True
    elif low_accuracy:
        reason = f"direction accuracy {accuracy:.1%} < {accuracy_threshold:.1%}"
        should = True
    elif high_brier:
        reason = f"brier score {brier:.3f} > {brier_threshold:.3f}"
        should = True
    else:
        reason = "model quality within thresholds"
        should = False

    return RetrainRecommendation(
        should_retrain=should,
        reason=reason,
        evaluated=evaluated,
        direction_accuracy=accuracy,
        brier_score=brier,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
    )


def run_auto_retrain(
    store: ForecastStore,
    symbol: str,
    bars: list[OHLCVBar],
    *,
    artifact_dir: str | Path = "data/models",
    min_evaluated: int = 50,
    accuracy_threshold: float = 0.52,
    brier_threshold: float = 0.26,
    train_config: TrainConfig | None = None,
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
    config_fingerprint_value: str = "",
) -> AutoRetrainResult:
    return run_auto_retrain_all_horizons(
        store,
        symbol,
        bars,
        horizons=[(train_config or TrainConfig()).horizon],
        artifact_dir=artifact_dir,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
        train_config=train_config,
        funding_rates=funding_rates,
        open_interest=open_interest,
        config_fingerprint_value=config_fingerprint_value,
    )


def run_auto_retrain_all_horizons(
    store: ForecastStore,
    symbol: str,
    bars: list[OHLCVBar],
    *,
    horizons: list[int],
    artifact_dir: str | Path = "data/models",
    min_evaluated: int = 50,
    accuracy_threshold: float = 0.52,
    brier_threshold: float = 0.26,
    train_config: TrainConfig | None = None,
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
    config_fingerprint_value: str = "",
) -> AutoRetrainResult:
    checked = check_retrain_needed(
        store,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
    )
    if not checked.should_retrain:
        return AutoRetrainResult(
            checked=checked,
            trained=False,
            reason="quality within thresholds",
        )

    base_config = train_config or TrainConfig(
        horizon=horizons[0] if horizons else 12,
        min_bars=40,
        min_train_samples=60,
        step=6,
        calibrate=True,
        feature_set="extended",
    )
    trainer = DirectionTrainer()
    results: list[TrainResult] = []
    last_error = ""
    for horizon in horizons:
        config = TrainConfig(
            horizon=horizon,
            config_fingerprint=config_fingerprint_value,
            min_bars=base_config.min_bars,
            min_train_samples=base_config.min_train_samples,
            step=base_config.step,
            direction_threshold=base_config.direction_threshold,
            backend=base_config.backend,
            feature_set=base_config.feature_set,
            calibrate=base_config.calibrate,
            tune=base_config.tune,
        )
        try:
            train_result = trainer.train_walkforward(
                symbol,
                bars,
                config,
                artifact_dir=artifact_dir,
                funding_rates=funding_rates,
                open_interest=open_interest,
            )
            results.append(train_result)
        except (ImportError, ValueError) as exc:
            last_error = str(exc)
            break

    if not results:
        return AutoRetrainResult(
            checked=checked,
            trained=False,
            reason=last_error or "training failed",
        )
    if config_fingerprint_value:
        from sigforge.layer2_forecast.training.manifest import (
            write_manifests_for_results,
        )

        write_manifests_for_results(
            results,
            bars=bars,
            settings=None,
            artifact_dir=artifact_dir,
            config_fingerprint_override=config_fingerprint_value,
        )

    last = results[-1]
    return AutoRetrainResult(
        checked=checked,
        trained=True,
        train_result=last,
        train_results=results,
        artifact_path=last.artifact_path,
        reason=checked.reason,
    )


def _mean_brier(store: ForecastStore) -> float | None:
    import sqlite3

    with sqlite3.connect(store._path) as conn:
        rows = conn.execute(
            """
            SELECT direction_prob, direction_correct
            FROM forecast_records
            WHERE outcome_checked = 1 AND direction_prob IS NOT NULL
            """
        ).fetchall()
    if not rows:
        return None
    total = 0.0
    for prob, correct in rows:
        y = float(correct or 0)
        total += (float(prob) - y) ** 2
    return total / len(rows)
