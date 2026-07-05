from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.training.extended_features import EXTENDED_FEATURE_NAMES, extract_extended_features
from sigforge.layer2_forecast.training.history_data import align_series_to_bars
from sigforge.layer2_forecast.training.ohlcv_features import OHLCV_FEATURE_NAMES, extract_ohlcv_features

METADATA_ALIGNED_FUNDING = "aligned_funding_rates"
METADATA_ALIGNED_OI = "aligned_open_interest"
METADATA_FEATURE_MODE = "derivative_feature_mode"
METADATA_FUNDING_SERIES = "funding_series"
METADATA_OI_SERIES = "oi_series"


def build_ml_features(
    snapshot: MarketSnapshot,
    feature_names: list[str],
    *,
    horizon: int | None = None,
    horizon_norm_divisor: float = 48.0,
) -> dict[str, float]:
    """Single entry point for training-compatible feature vectors from a snapshot."""
    from sigforge.layer2_forecast.training.extended_features import HORIZON_FEATURE_NAME

    if _needs_extended(feature_names):
        funding, oi, mode = resolve_derivative_series(snapshot)
        snapshot.metadata[METADATA_FEATURE_MODE] = mode
        feats = extract_extended_features(
            snapshot.ohlcv or [],
            funding_rates=funding,
            open_interest=oi,
        )
    else:
        feats = extract_ohlcv_features(snapshot.ohlcv or [])
    if HORIZON_FEATURE_NAME in feature_names and horizon is not None:
        feats[HORIZON_FEATURE_NAME] = horizon / horizon_norm_divisor
    if _needs_graph(feature_names):
        from sigforge.layer2_graph.features import compute_graph_ml_features

        feats.update(compute_graph_ml_features(snapshot.metadata))
    return feats


def resolve_derivative_series(snapshot: MarketSnapshot) -> tuple[list[float], list[float], str]:
    bars = snapshot.ohlcv or []
    n = len(bars)
    if n == 0:
        return [], [], "empty"

    aligned_funding = snapshot.metadata.get(METADATA_ALIGNED_FUNDING)
    aligned_oi = snapshot.metadata.get(METADATA_ALIGNED_OI)
    if _series_matches(aligned_funding, n) and _series_matches(aligned_oi, n):
        return list(aligned_funding), list(aligned_oi), "aligned_history"

    funding_series = snapshot.metadata.get(METADATA_FUNDING_SERIES)
    oi_series = snapshot.metadata.get(METADATA_OI_SERIES)
    if funding_series or oi_series:
        funding = (
            align_series_to_bars(bars, list(funding_series))
            if funding_series
            else _scalar_series(snapshot.funding_rate, n)
        )
        oi = (
            align_series_to_bars(bars, list(oi_series))
            if oi_series
            else _scalar_series(snapshot.open_interest, n)
        )
        return funding, oi, "aligned_history"

    return _scalar_series(snapshot.funding_rate, n), _scalar_series(snapshot.open_interest, n), "scalar_fallback"


def attach_aligned_derivatives(
    snapshot: MarketSnapshot,
    *,
    funding_rates: list[float] | None = None,
    open_interest: list[float] | None = None,
) -> MarketSnapshot:
    """Attach bar-aligned derivative series for the current snapshot window."""
    n = len(snapshot.ohlcv or [])
    if funding_rates is not None and len(funding_rates) >= n:
        snapshot.metadata[METADATA_ALIGNED_FUNDING] = list(funding_rates[:n])
    if open_interest is not None and len(open_interest) >= n:
        snapshot.metadata[METADATA_ALIGNED_OI] = list(open_interest[:n])
    if (
        _series_matches(snapshot.metadata.get(METADATA_ALIGNED_FUNDING), n)
        or _series_matches(snapshot.metadata.get(METADATA_ALIGNED_OI), n)
    ):
        snapshot.metadata[METADATA_FEATURE_MODE] = "aligned_history"
    return snapshot


def _needs_extended(feature_names: list[str]) -> bool:
    return any(name in EXTENDED_FEATURE_NAMES for name in feature_names)


def _needs_graph(feature_names: list[str]) -> bool:
    from sigforge.layer2_graph.features import GRAPH_ML_FEATURE_NAMES

    return any(name in GRAPH_ML_FEATURE_NAMES for name in feature_names)


def _series_matches(series: object, n: int) -> bool:
    return isinstance(series, list) and len(series) == n


def _scalar_series(value: float | None, n: int) -> list[float]:
    return [float(value or 0.0)] * n
