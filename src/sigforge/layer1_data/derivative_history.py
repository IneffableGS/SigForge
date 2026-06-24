from __future__ import annotations

from pathlib import Path

from sigforge.layer1_data.feature_store import FeatureStore
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.sources.funding_history import (
    fetch_funding_history,
    fetch_open_interest_history,
    normalize_oi_period,
)
from sigforge.layer2_forecast.training.history_data import align_series_to_bars
from sigforge.layer2_forecast.training.snapshot_features import (
    METADATA_ALIGNED_FUNDING,
    METADATA_ALIGNED_OI,
    METADATA_FEATURE_MODE,
    METADATA_FUNDING_SERIES,
    METADATA_OI_SERIES,
    attach_aligned_derivatives,
)


def resolve_feature_store(
    *,
    enabled: bool = True,
    store_dir: str | Path = "data/feature_store",
) -> FeatureStore | None:
    if not enabled:
        return None
    return FeatureStore(Path(store_dir) / "derivatives.db")


async def _load_series(
    store: FeatureStore | None,
    symbol: str,
    series_type: str,
    fetcher,
    *,
    limit: int,
) -> list[tuple[int, float]]:
    if store is not None:
        cached = store.get_series(symbol, series_type)
        if len(cached) >= min(limit, 20):
            return cached[-limit:]
    series = await fetcher()
    if store is not None and series:
        store.put_series(symbol, series_type, series)
    return series


async def enrich_snapshot_derivative_history(
    snapshot: MarketSnapshot,
    *,
    feature_store: FeatureStore | None = None,
) -> MarketSnapshot:
    """Fetch and align funding/OI history to snapshot OHLCV bars."""
    if not snapshot.ohlcv:
        return snapshot
    try:
        limit = min(len(snapshot.ohlcv), 500)
        funding_series = await _load_series(
            feature_store,
            snapshot.symbol,
            "funding",
            lambda: fetch_funding_history(snapshot.symbol, limit=limit),
            limit=limit,
        )
        oi_period = normalize_oi_period(snapshot.timeframe)
        oi_series = await _load_series(
            feature_store,
            snapshot.symbol,
            f"open_interest:{oi_period}",
            lambda: fetch_open_interest_history(
                snapshot.symbol,
                period=oi_period,
                limit=limit,
            ),
            limit=limit,
        )
        funding_aligned = align_series_to_bars(snapshot.ohlcv, funding_series)
        oi_aligned = align_series_to_bars(snapshot.ohlcv, oi_series)
        snapshot.metadata[METADATA_FUNDING_SERIES] = funding_series
        snapshot.metadata[METADATA_OI_SERIES] = oi_series
        snapshot.metadata["oi_period"] = oi_period
        attach_aligned_derivatives(
            snapshot,
            funding_rates=funding_aligned,
            open_interest=oi_aligned,
        )
        snapshot.metadata[METADATA_FEATURE_MODE] = "aligned_history"
    except Exception as exc:  # noqa: BLE001
        snapshot.metadata["derivative_history_error"] = str(exc)
    return snapshot


async def prepare_backtest_derivatives(
    symbol: str,
    bars: list[OHLCVBar],
    *,
    timeframe: str = "1h",
    fetch: bool = True,
    feature_store: FeatureStore | None = None,
) -> tuple[list[float] | None, list[float] | None]:
    """Fetch and pre-align derivative series for historical replay loops."""
    if not fetch or not bars:
        return None, None
    try:
        limit = min(len(bars), 500)
        oi_period = normalize_oi_period(timeframe)
        funding_series = await _load_series(
            feature_store,
            symbol,
            "funding",
            lambda: fetch_funding_history(symbol, limit=limit),
            limit=limit,
        )
        oi_series = await _load_series(
            feature_store,
            symbol,
            f"open_interest:{oi_period}",
            lambda: fetch_open_interest_history(symbol, period=oi_period, limit=limit),
            limit=limit,
        )
        return build_backtest_derivative_context(bars, funding_series=funding_series, oi_series=oi_series)
    except Exception:  # noqa: BLE001
        return None, None


def build_backtest_derivative_context(
    bars: list[OHLCVBar],
    *,
    funding_series: list[tuple[int, float]] | None = None,
    oi_series: list[tuple[int, float]] | None = None,
) -> tuple[list[float] | None, list[float] | None]:
    """Pre-align full-bar derivative series for walk-forward / replay loops."""
    if not bars:
        return None, None
    funding = align_series_to_bars(bars, funding_series) if funding_series else None
    oi = align_series_to_bars(bars, oi_series) if oi_series else None
    return funding, oi


def snapshot_with_derivatives(
    symbol: str,
    window: list[OHLCVBar],
    *,
    funding_full: list[float] | None,
    oi_full: list[float] | None,
    funding_rate: float | None = None,
    open_interest: float | None = None,
) -> MarketSnapshot:
    snap = MarketSnapshot(
        symbol=symbol,
        ohlcv=window,
        funding_rate=funding_rate if funding_rate is not None else (funding_full[-1] if funding_full else None),
        open_interest=open_interest if open_interest is not None else (oi_full[-1] if oi_full else None),
    )
    if funding_full or oi_full:
        attach_aligned_derivatives(
            snap,
            funding_rates=funding_full[: len(window)] if funding_full else None,
            open_interest=oi_full[: len(window)] if oi_full else None,
        )
    return snap
