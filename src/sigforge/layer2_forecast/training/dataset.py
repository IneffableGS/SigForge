from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sigforge.contracts.feature_label_time import FeatureLabelTimeRecord
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.extended_features import EXTENDED_FEATURE_NAMES, extract_extended_features
from sigforge.layer2_forecast.training.labels import direction_label, forward_return
from sigforge.layer2_forecast.training.ohlcv_features import OHLCV_FEATURE_NAMES, extract_ohlcv_features
from sigforge.layer2_forecast.regime_engine_v3 import detect_training_regime


@dataclass
class TrainingRow:
    bar_index: int
    features: dict[str, float]
    label: int
    forward_return: float
    regime: str = "ranging"
    # Label horizon in bars: the label is realized at bar_index + horizon.
    horizon: int | None = None
    feature_available_ts_ms: int | None = None
    decision_ts_ms: int | None = None
    label_realized_ts_ms: int | None = None


def training_row_time_record(row: TrainingRow) -> FeatureLabelTimeRecord:
    """Convert a ``TrainingRow`` into a three-clock ``FeatureLabelTimeRecord``."""
    if (
        row.feature_available_ts_ms is None
        or row.decision_ts_ms is None
        or row.label_realized_ts_ms is None
    ):
        raise ValueError("TrainingRow missing three-clock timestamp metadata")
    return FeatureLabelTimeRecord(
        feature_available_ts_ms=row.feature_available_ts_ms,
        decision_ts_ms=row.decision_ts_ms,
        label_realized_ts_ms=row.label_realized_ts_ms,
        record_id=f"bar:{row.bar_index}",
    )


FeatureSet = Literal["ohlcv", "extended"]


def feature_names_for(feature_set: FeatureSet, *, graph_features: bool = False) -> list[str]:
    if feature_set == "extended":
        names = list(EXTENDED_FEATURE_NAMES)
    else:
        names = list(OHLCV_FEATURE_NAMES)
    if graph_features:
        from sigforge.layer2_graph.features import GRAPH_ML_FEATURE_NAMES

        names.extend(GRAPH_ML_FEATURE_NAMES)
    return names


def build_training_rows(
    bars: list[OHLCVBar],
    *,
    horizon: int,
    min_bars: int = 40,
    direction_threshold: float = 0.001,
    feature_set: FeatureSet = "ohlcv",
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
) -> list[TrainingRow]:
    rows: list[TrainingRow] = []
    last_index = len(bars) - horizon - 1
    for i in range(min_bars, last_index + 1):
        window = bars[: i + 1]
        fwd = forward_return(bars, i, horizon)
        if feature_set == "extended":
            fr = funding_rates[: i + 1] if funding_rates else None
            oi = open_interest[: i + 1] if open_interest else None
            features = extract_extended_features(window, funding_rates=fr, open_interest=oi)
        else:
            features = extract_ohlcv_features(window)
        rows.append(
            TrainingRow(
                bar_index=i,
                features=features,
                label=direction_label(fwd, threshold=direction_threshold),
                forward_return=fwd,
                regime=detect_training_regime(window),
                horizon=horizon,
                feature_available_ts_ms=int(bars[i].timestamp),
                decision_ts_ms=int(bars[i].timestamp),
                label_realized_ts_ms=int(bars[i + horizon].timestamp),
            )
        )
    return rows
