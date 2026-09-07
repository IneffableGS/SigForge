"""ExperimentalStrategyDataAdapter - closed-candle consumer over MarketDataHub.

Read-only seam. Never computes MA, never decides direction, never touches
execution/ledger/certification. Failure statuses mean NO DECISION.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from sigforge.experiments.contracts import (
    ExperimentalMarketDataSnapshot,
    canonical_json,
    sha256_hex,
)
from sigforge.layer1_data.models import MarketSnapshot

INTERVAL_MS_BY_TIMEFRAME: dict[str, int] = {"5m": 300_000}

DEFAULT_MIN_CLOSED_BARS = 21
DEFAULT_STALE_AFTER_MS = 600_000  # 2 intervals
_BAR_KEYS = ("timestamp", "open", "high", "low", "close", "volume")


def _interval_ms(timeframe: str) -> int | None:
    return INTERVAL_MS_BY_TIMEFRAME.get(timeframe)


def _canonical_bar(bar: dict[str, Any]) -> dict[str, float | int]:
    return {k: bar[k] for k in _BAR_KEYS}


def _bar_close_ms(bar: dict[str, Any], interval_ms: int) -> int:
    return int(bar["timestamp"]) + interval_ms


def _invalid(
    *,
    symbol: str,
    timeframe: str,
    reason: str,
    source: str,
    source_provenance: str,
    observed_at: int,
) -> ExperimentalMarketDataSnapshot:
    return ExperimentalMarketDataSnapshot(
        symbol=symbol,
        timeframe=timeframe,
        closed_bars=(),
        latest_closed_open_time=None,
        latest_closed_close_time=None,
        source=source,
        source_provenance=source_provenance,
        quality_status="DATA_INVALID",
        reason=reason,
        observed_at=observed_at,
    )


def build_snapshot_from_raw(
    *,
    symbol: str,
    timeframe: str,
    bars: Sequence[dict[str, Any]],
    observed_at_ms: int,
    min_closed: int = DEFAULT_MIN_CLOSED_BARS,
    stale_after_ms: int = DEFAULT_STALE_AFTER_MS,
    source: str = "binance-futures-klines",
    source_provenance: str = "",
) -> ExperimentalMarketDataSnapshot:
    """Validate raw kline bars into one immutable closed-candle snapshot.

    A single ``observed_at_ms`` is frozen for the whole evaluation. Bars whose
    close_time > observed_at_ms are in-progress and dropped; remaining bars
    must be contiguous 5-minute closed candles.
    """
    interval_ms = _interval_ms(timeframe)
    if interval_ms is None:
        return _invalid(
            symbol=symbol,
            timeframe=timeframe,
            reason=f"unsupported timeframe: {timeframe}",
            source=source,
            source_provenance=source_provenance,
            observed_at=observed_at_ms,
        )
    if not bars:
        snap = ExperimentalMarketDataSnapshot(
            symbol=symbol,
            timeframe=timeframe,
            closed_bars=(),
            latest_closed_open_time=None,
            latest_closed_close_time=None,
            source=source,
            source_provenance=source_provenance,
            quality_status="DATA_UNAVAILABLE",
            reason="no bars returned",
            observed_at=observed_at_ms,
        )
        return _finish(snap)

    parsed: list[dict[str, float | int]] = []
    for raw in bars:
        try:
            bar = _canonical_bar(raw)
            ts = int(bar["timestamp"])
            o = float(bar["open"])
            h = float(bar["high"])
            lo = float(bar["low"])
            c = float(bar["close"])
            v = float(bar["volume"])
        except (KeyError, TypeError, ValueError):
            return _invalid(
                symbol=symbol,
                timeframe=timeframe,
                reason="malformed bar",
                source=source,
                source_provenance=source_provenance,
                observed_at=observed_at_ms,
            )
        if not all(math.isfinite(x) for x in (o, h, lo, c, v)):
            return _invalid(
                symbol=symbol,
                timeframe=timeframe,
                reason="non-finite OHLCV",
                source=source,
                source_provenance=source_provenance,
                observed_at=observed_at_ms,
            )
        if not (lo <= o <= h and lo <= c <= h):
            return _invalid(
                symbol=symbol,
                timeframe=timeframe,
                reason="invalid OHLC ordering",
                source=source,
                source_provenance=source_provenance,
                observed_at=observed_at_ms,
            )
        parsed.append(
            {
                "timestamp": ts,
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": v,
            }
        )

    # Single frozen boundary t0; drop only in-progress tail bars.
    closed = [
        bar
        for bar in parsed
        if _bar_close_ms(bar, interval_ms) <= observed_at_ms
    ]
    if not closed:
        snap = ExperimentalMarketDataSnapshot(
            symbol=symbol,
            timeframe=timeframe,
            closed_bars=(),
            latest_closed_open_time=None,
            latest_closed_close_time=None,
            source=source,
            source_provenance=source_provenance,
            quality_status="STALE_DATA",
            reason="no closed bar at or before observed_at",
            observed_at=observed_at_ms,
        )
        return _finish(snap)

    for prev, cur in zip(closed, closed[1:]):
        gap_ms = int(cur["timestamp"]) - int(prev["timestamp"])
        if gap_ms != interval_ms:
            return _invalid(
                symbol=symbol,
                timeframe=timeframe,
                reason=f"non-contiguous timestamps (gap_ms={gap_ms})",
                source=source,
                source_provenance=source_provenance,
                observed_at=observed_at_ms,
            )
        if int(cur["timestamp"]) <= int(prev["timestamp"]):
            return _invalid(
                symbol=symbol,
                timeframe=timeframe,
                reason="duplicate or out-of-order timestamp",
                source=source,
                source_provenance=source_provenance,
                observed_at=observed_at_ms,
            )

    if len(closed) < min_closed:
        snap = ExperimentalMarketDataSnapshot(
            symbol=symbol,
            timeframe=timeframe,
            closed_bars=tuple(closed),
            latest_closed_open_time=int(closed[-1]["timestamp"]),
            latest_closed_close_time=_bar_close_ms(closed[-1], interval_ms),
            source=source,
            source_provenance=source_provenance,
            quality_status="INSUFFICIENT_HISTORY",
            reason=f"only {len(closed)} closed bars (< {min_closed})",
            observed_at=observed_at_ms,
        )
        return _finish(snap)

    latest_close = _bar_close_ms(closed[-1], interval_ms)
    if latest_close < observed_at_ms - stale_after_ms:
        snap = ExperimentalMarketDataSnapshot(
            symbol=symbol,
            timeframe=timeframe,
            closed_bars=tuple(closed),
            latest_closed_open_time=int(closed[-1]["timestamp"]),
            latest_closed_close_time=latest_close,
            source=source,
            source_provenance=source_provenance,
            quality_status="STALE_DATA",
            reason=f"latest closed bar too old: {latest_close}",
            observed_at=observed_at_ms,
        )
        return _finish(snap)

    snap = ExperimentalMarketDataSnapshot(
        symbol=symbol,
        timeframe=timeframe,
        closed_bars=tuple(closed),
        latest_closed_open_time=int(closed[-1]["timestamp"]),
        latest_closed_close_time=latest_close,
        source=source,
        source_provenance=source_provenance,
        quality_status="READY",
        observed_at=observed_at_ms,
    )
    return _finish(snap)


def _finish(snap: ExperimentalMarketDataSnapshot) -> ExperimentalMarketDataSnapshot:
    fingerprint = sha256_hex(
        canonical_json(
            {
                "symbol": snap.symbol,
                "timeframe": snap.timeframe,
                "closed_bars": snap.closed_bars,
                "source": snap.source,
                "source_provenance": snap.source_provenance,
                "quality_status": snap.quality_status,
                "reason": snap.reason,
            }
        )
    )
    object.__setattr__(snap, "fingerprint", fingerprint)
    return snap


def build_snapshot_from_hub(
    hub_snapshot: MarketSnapshot,
    *,
    expected_symbol: str,
    expected_timeframe: str,
    observed_at_ms: int,
    min_closed: int = DEFAULT_MIN_CLOSED_BARS,
    stale_after_ms: int = DEFAULT_STALE_AFTER_MS,
) -> ExperimentalMarketDataSnapshot:
    """Adapt an existing MarketDataHub MarketSnapshot (no new market client)."""
    source = "market-data-hub"
    if hub_snapshot.symbol != expected_symbol or (
        hub_snapshot.timeframe or expected_timeframe
    ) != expected_timeframe:
        return _invalid(
            symbol=expected_symbol,
            timeframe=expected_timeframe,
            reason=(
                f"hub snapshot mismatch: symbol={hub_snapshot.symbol!r} "
                f"timeframe={hub_snapshot.timeframe!r}"
            ),
            source=source,
            source_provenance="",
            observed_at=observed_at_ms,
        )
    bars = [bar.model_dump(mode="json") for bar in hub_snapshot.ohlcv]
    return build_snapshot_from_raw(
        symbol=expected_symbol,
        timeframe=expected_timeframe,
        bars=bars,
        observed_at_ms=observed_at_ms,
        min_closed=min_closed,
        stale_after_ms=stale_after_ms,
        source=source,
        source_provenance=f"hub:{hub_snapshot.symbol}:{hub_snapshot.timeframe}",
    )
