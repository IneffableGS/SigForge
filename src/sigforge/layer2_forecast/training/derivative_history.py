from __future__ import annotations

from pathlib import Path

from sigforge.layer1_data.feature_store import FeatureStore
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.sources.funding_history import (
    fetch_funding_history_with_source,
    fetch_open_interest_history_with_source,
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


_FUNDING_MAX_LAG_MS = 9 * 3_600_000  # funding settles every 8 h
_PERIOD_MS = {"5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "2h": 7_200_000,
              "4h": 14_400_000, "6h": 21_600_000, "12h": 43_200_000, "1d": 86_400_000}


def required_end_ms(bars: list[OHLCVBar], series_type: str) -> int | None:
    """Newest timestamp a cached series must reach to describe ``bars``."""
    if not bars:
        return None
    if series_type == "funding":
        lag = _FUNDING_MAX_LAG_MS
    else:
        lag = 2 * _PERIOD_MS.get(series_type.split(":", 1)[-1], 3_600_000)
    return int(bars[-1].timestamp) - lag


async def _load_series(
    store: FeatureStore | None,
    symbol: str,
    series_type: str,
    fetcher,
    *,
    limit: int,
    required_end: int | None = None,
) -> tuple[list[tuple[int, float]], str]:
    """Load a (series, source) tuple; cached series are marked with source 'cache'.

    The cache is used only when it reaches ``required_end``: before
    2026-10-26 (HG-FIX-1026E, D3) any 20 cached points were returned, so
    snapshots got May-June 2026 funding / OI as their "history".
    """
    if store is not None:
        cached = store.get_series(symbol, series_type)
        fresh = required_end is None or (cached and cached[-1][0] >= required_end)
        if len(cached) >= min(limit, 20) and fresh:
            return cached[-limit:], "cache"
    series, source = await fetcher()
    if store is not None and series:
        store.put_series(symbol, series_type, series)
    return series, source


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
        funding_series, funding_source = await _load_series(
            feature_store,
            snapshot.symbol,
            "funding",
            lambda: fetch_funding_history_with_source(snapshot.symbol, limit=limit),
            limit=limit,
            required_end=required_end_ms(snapshot.ohlcv, "funding"),
        )
        oi_period = normalize_oi_period(snapshot.timeframe)
        oi_series, oi_source = await _load_series(
            feature_store,
            snapshot.symbol,
            f"open_interest:{oi_period}",
            lambda: fetch_open_interest_history_with_source(
                snapshot.symbol,
                period=oi_period,
                limit=limit,
            ),
            limit=limit,
            required_end=required_end_ms(snapshot.ohlcv, f"open_interest:{oi_period}"),
        )
        funding_aligned = align_series_to_bars(snapshot.ohlcv, funding_series)
        oi_aligned = align_series_to_bars(snapshot.ohlcv, oi_series)
        snapshot.metadata[METADATA_FUNDING_SERIES] = funding_series
        snapshot.metadata[METADATA_OI_SERIES] = oi_series
        snapshot.metadata["oi_period"] = oi_period
        # Data provenance: which venue supplied the series (binance | gate | cache).
        snapshot.metadata["funding_source"] = funding_source
        snapshot.metadata["oi_source"] = oi_source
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
        funding_series, _ = await _load_series(
            feature_store,
            symbol,
            "funding",
            lambda: fetch_funding_history_with_source(symbol, limit=limit),
            limit=limit,
            required_end=required_end_ms(bars, "funding"),
        )
        oi_series, _ = await _load_series(
            feature_store,
            symbol,
            f"open_interest:{oi_period}",
            lambda: fetch_open_interest_history_with_source(
                symbol, period=oi_period, limit=limit
            ),
            limit=limit,
            required_end=required_end_ms(bars, f"open_interest:{oi_period}"),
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
