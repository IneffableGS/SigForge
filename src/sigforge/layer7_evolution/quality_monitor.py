from __future__ import annotations

from dataclasses import dataclass

from sigforge.core.observability.metrics import Metrics
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer7_evolution.prediction_retrain import RetrainRecommendation, check_retrain_needed


@dataclass
class ModelQualitySnapshot:
    evaluated: int
    direction_accuracy: float | None
    brier_score: float | None
    should_retrain: bool
    reason: str


def observe_model_quality(
    store: ForecastStore,
    metrics: Metrics,
    *,
    min_evaluated: int = 50,
    accuracy_threshold: float = 0.52,
    brier_threshold: float = 0.26,
    symbol: str = "all",
) -> ModelQualitySnapshot:
    """Publish forecast quality gauges and return the latest snapshot."""
    rec = check_retrain_needed(
        store,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
    )
    labels = {"symbol": symbol.replace("/", "_")}
    if rec.direction_accuracy is not None:
        metrics.set_gauge("forecast_direction_accuracy", rec.direction_accuracy, labels)
    if rec.brier_score is not None:
        metrics.set_gauge("forecast_brier_score", rec.brier_score, labels)
    metrics.set_gauge("forecast_should_retrain", 1.0 if rec.should_retrain else 0.0, labels)
    metrics.set_gauge("forecast_evaluated_count", float(rec.evaluated), labels)
    return ModelQualitySnapshot(
        evaluated=rec.evaluated,
        direction_accuracy=rec.direction_accuracy,
        brier_score=rec.brier_score,
        should_retrain=rec.should_retrain,
        reason=rec.reason,
    )


def quality_report(
    store: ForecastStore,
    *,
    min_evaluated: int = 50,
    accuracy_threshold: float = 0.52,
    brier_threshold: float = 0.26,
) -> RetrainRecommendation:
    return check_retrain_needed(
        store,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
    )
