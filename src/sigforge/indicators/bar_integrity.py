"""UTC bar clock, strict resampling, and research-summary comparability.

This module does not change ``resample_ohlcv`` or any backtest. Local coverage
counts describe stores already on disk. They are not a Binance historical audit
and they do not authorize orders.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.indicators.series import MINUTE_MS, OHLCVSeries

CLOSE_EQ_OPEN_PLUS_TIMEFRAME = "CLOSE_EQ_OPEN_PLUS_TIMEFRAME"
AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE = "AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE"
EXCHANGE_CLOSE_TIME_ABSENT = "EXCHANGE_CLOSE_TIME_ABSENT"
EXCHANGE_CLOSE_TIME_MATCHES = "EXCHANGE_CLOSE_TIME_MATCHES"
LOCAL_STORE_ONLY = "LOCAL_STORE_ONLY"
BINANCE_HISTORICAL_AUDIT_NOT_RUN = "NOT_RUN"
FUNDING_GRID_NOT_CLASSIFIED = "NOT_CLASSIFIED"
FUNDING_PNL_NOT_COMPUTED = "NOT_COMPUTED"
SHARPE_ANNUALIZATION_METHOD = "NAIVE_SQRT_PERIODS"
NAIVE_SQRT_PERIODS = SHARPE_ANNUALIZATION_METHOD
RETURN_AUTOCORRELATION_NOT_ASSESSED = "NOT_ASSESSED"
ANNUALIZATION_NOT_APPLICABLE = "ANNUALIZATION_NOT_APPLICABLE"
ANNUALIZATION_APPLICABLE = "APPLICABLE"
MISSING_OR_UNEQUAL_SAMPLES = "MISSING_OR_UNEQUAL_SAMPLES"
OVERLAPPING_RETURN_INTERVALS = "OVERLAPPING_RETURN_INTERVALS"
TOO_FEW_SAMPLES = "TOO_FEW_SAMPLES"

MS_PER_YEAR = 365 * 24 * 60 * 60 * 1000

_MINUTE_DB = Path("research") / "studies" / "minute_klines.db"
_TF_DB = Path("research") / "studies" / "timeframe_klines.db"
_SPOT_DB = Path("panels_v2") / "ohlcv_v2.db"
_FUNDING_DB = Path("research") / "universe100" / "derivatives.db"
_SPOT_TIMEFRAMES = {60: "1h", 240: "4h"}


@dataclass(frozen=True)
class BarTime:
    """One bar's open and theoretical close. Availability is an assumption."""

    open_ts: int
    close_ts: int
    timeframe_ms: int
    close_rule: str
    availability: str
    exchange_close_ts: int | None
    exchange_close_status: str


@dataclass(frozen=True)
class ReturnSample:
    """One return on the half-open interval ``[return_start_ts, return_end_ts)``."""

    return_start_ts: int
    return_end_ts: int
    value: float


@dataclass(frozen=True)
class Annualization:
    applicable: bool
    status: str
    reason: str | None
    periods_per_year: float | None
    method: str = SHARPE_ANNUALIZATION_METHOD
    autocorrelation: str = RETURN_AUTOCORRELATION_NOT_ASSESSED


@dataclass(frozen=True)
class StrictResample:
    series: OHLCVSeries
    buckets: dict[str, int]
    dropped_incomplete: int


@dataclass(frozen=True)
class ResearchSummary:
    """Comparable only when universe, cost model, window, and stride match.

    ``sample_stride_ms`` is the fixed spacing of return observations.
    ``holding_duration_ms`` is recorded separately and does not decide annualization.
    """

    universe_id: str
    cost_model_id: str
    sample_start: int
    sample_end: int
    bar_minutes: int
    sample_stride_ms: int
    holding_duration_ms: int | None
    annualization: Annualization
    gross_return: float | None = None
    net_return: float | None = None
    turnover: float | None = None
    transaction_costs: float | None = None
    funding_pnl: float | None = None
    max_drawdown: float | None = None
    sharpe: float | None = None
    calmar: float | None = None
    exposure: float | None = None
    trade_count: int | None = None


def theoretical_close_ts(open_ts: int, timeframe_ms: int) -> int:
    if timeframe_ms <= 0:
        raise ValueError("timeframe_ms must be positive")
    return int(open_ts) + int(timeframe_ms)


def bar_time(open_ts: int, timeframe_ms: int, *, exchange_close_ts: int | None = None) -> BarTime:
    """Theoretical close is ``open + timeframe``. A raw exchange end is the inclusive last millisecond."""
    close_ts = theoretical_close_ts(open_ts, timeframe_ms)
    if exchange_close_ts is None:
        raw: int | None = None
        status = EXCHANGE_CLOSE_TIME_ABSENT
    else:
        raw = int(exchange_close_ts)
        if raw + 1 != close_ts:
            raise ValueError(
                "EXCHANGE_CLOSE_TIME must be the inclusive last millisecond, one millisecond before theoretical close"
            )
        status = EXCHANGE_CLOSE_TIME_MATCHES
    return BarTime(
        open_ts=int(open_ts),
        close_ts=close_ts,
        timeframe_ms=int(timeframe_ms),
        close_rule=CLOSE_EQ_OPEN_PLUS_TIMEFRAME,
        availability=AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE,
        exchange_close_ts=raw,
        exchange_close_status=status,
    )


def decision_readable(decision_ts: int, close_ts: int) -> bool:
    """A bar may be read only at or after its theoretical close."""
    return int(decision_ts) >= int(close_ts)


def check_open_times(ts: np.ndarray, timeframe_ms: int) -> None:
    """Reject misaligned, duplicate, or reversed open timestamps."""
    if timeframe_ms <= 0:
        raise ValueError("timeframe_ms must be positive")
    arr = np.asarray(ts, dtype=np.int64)
    if arr.size == 0:
        return
    if np.any(arr % int(timeframe_ms) != 0):
        raise ValueError("MISALIGNED open time")
    diffs = np.diff(arr)
    if np.any(diffs == 0):
        raise ValueError("DUPLICATE open time")
    if np.any(diffs < 0):
        raise ValueError("NON_MONOTONIC open time")


def classify_utc_buckets(open_ts: np.ndarray, source_ms: int, target_ms: int) -> dict[str, int]:
    """Count missing, interior-incomplete, and edge-incomplete UTC buckets.

    A bucket is ``[bucket_open, bucket_close)`` with ``bucket_open`` on a UTC epoch boundary.
    The first and last observed buckets are edges. Empty buckets between them are missing,
    not incomplete.
    """
    if source_ms <= 0 or target_ms <= 0:
        raise ValueError("timeframe must be positive")
    if target_ms < source_ms or target_ms % source_ms != 0:
        raise ValueError("target timeframe must be a positive multiple of the source timeframe")
    expected = target_ms // source_ms
    arr = np.asarray(open_ts, dtype=np.int64)
    if arr.size > 1 and np.any(np.diff(arr) < 0):
        arr = np.sort(arr)
    counts = {
        "MISSING_BUCKETS": 0,
        "INCOMPLETE_BUCKETS": 0,
        "INCOMPLETE_EDGE_BUCKETS": 0,
        "COMPLETE_BUCKETS": 0,
    }
    if arr.size == 0:
        return counts
    bucket_ids = arr // target_ms
    first, last = int(bucket_ids[0]), int(bucket_ids[-1])
    present: dict[int, int] = {}
    for bucket_id in bucket_ids:
        key = int(bucket_id)
        present[key] = present.get(key, 0) + 1
    for bucket_id in range(first, last + 1):
        got = present.get(bucket_id, 0)
        edge = bucket_id == first or bucket_id == last
        if got == 0:
            counts["MISSING_BUCKETS"] += 1
        elif got == expected:
            counts["COMPLETE_BUCKETS"] += 1
        elif edge:
            counts["INCOMPLETE_EDGE_BUCKETS"] += 1
        else:
            counts["INCOMPLETE_BUCKETS"] += 1
    return counts


def strict_resample_ohlcv(
    series: OHLCVSeries,
    minutes: int,
    *,
    exchange_close_ts: np.ndarray | None = None,
) -> StrictResample:
    """Resample onto complete UTC buckets only. Incomplete buckets are dropped, not repaired.

    Membership uses source open time. An exchange close time, when supplied, is checked and
    then ignored for bucket assignment.
    """
    if minutes <= 0:
        raise ValueError("target timeframe must be positive")
    source_ms = series.timeframe_minutes * MINUTE_MS
    target_ms = minutes * MINUTE_MS
    check_open_times(series.ts, source_ms)
    if exchange_close_ts is not None:
        raw = np.asarray(exchange_close_ts, dtype=np.int64)
        if raw.shape != series.ts.shape:
            raise ValueError("EXCHANGE_CLOSE_TIME length must match the series")
        for open_ts, end_ts in zip(series.ts, raw, strict=True):
            bar_time(int(open_ts), source_ms, exchange_close_ts=int(end_ts))
    buckets = classify_utc_buckets(series.ts, source_ms, target_ms)
    dropped = buckets["INCOMPLETE_BUCKETS"] + buckets["INCOMPLETE_EDGE_BUCKETS"]
    if len(series) == 0 or buckets["COMPLETE_BUCKETS"] == 0:
        return StrictResample(_empty_series(minutes, series), buckets, dropped)

    expected = target_ms // source_ms
    ids = series.ts // target_ms
    starts = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])
    ends = np.r_[starts[1:], len(ids)]
    keep = [(int(a), int(b)) for a, b in zip(starts, ends, strict=True) if (b - a) == expected]
    out = _aggregate(series, keep, minutes)
    return StrictResample(out, buckets, dropped)


def assess_return_annualization(samples: Sequence[ReturnSample], *, sample_stride_ms: int) -> Annualization:
    """Annualize from the return-sample stride. Holding duration is not an input.

    Conventional annualization requires equal spacing, non-overlapping
    ``[return_start_ts, return_end_ts)`` intervals, and no missing sample on that grid.
    """
    if sample_stride_ms <= 0:
        raise ValueError("sample_stride_ms must be positive")
    ordered = sorted(samples, key=lambda sample: (sample.return_start_ts, sample.return_end_ts))
    for sample in ordered:
        if sample.return_end_ts <= sample.return_start_ts:
            raise ValueError("return interval must be non-empty")
    if len(ordered) < 2:
        return _refused(TOO_FEW_SAMPLES)
    for prev, nxt in zip(ordered, ordered[1:]):
        if nxt.return_start_ts - prev.return_start_ts != sample_stride_ms:
            return _refused(MISSING_OR_UNEQUAL_SAMPLES)
        if nxt.return_end_ts - prev.return_end_ts != sample_stride_ms:
            return _refused(MISSING_OR_UNEQUAL_SAMPLES)
        if nxt.return_start_ts < prev.return_end_ts:
            return _refused(OVERLAPPING_RETURN_INTERVALS)
    return Annualization(
        applicable=True,
        status=ANNUALIZATION_APPLICABLE,
        reason=None,
        periods_per_year=MS_PER_YEAR / sample_stride_ms,
    )


def naive_sharpe(samples: Sequence[ReturnSample], *, sample_stride_ms: int) -> float | None:
    """``mean / sample_std * sqrt(periods_per_year)``. No autocorrelation adjustment."""
    assessed = assess_return_annualization(samples, sample_stride_ms=sample_stride_ms)
    if not assessed.applicable or assessed.periods_per_year is None:
        return None
    ordered = sorted(samples, key=lambda sample: sample.return_start_ts)
    values = np.array([sample.value for sample in ordered], dtype=np.float64)
    if values.size < 2:
        return None
    scale = float(np.std(values, ddof=1))
    if not np.isfinite(scale) or scale == 0:
        return None
    return float(np.mean(values) / scale * np.sqrt(assessed.periods_per_year))


def summaries_comparable(left: ResearchSummary, right: ResearchSummary) -> bool:
    """Same universe, cost model, sample window, and return stride. Holding duration may differ."""
    return (
        left.universe_id == right.universe_id
        and left.cost_model_id == right.cost_model_id
        and left.sample_start == right.sample_start
        and left.sample_end == right.sample_end
        and left.sample_stride_ms == right.sample_stride_ms
    )


def local_coverage_report(data_dir: Path | str, *, timeframes: Sequence[int] = (5, 15, 60, 240)) -> dict:
    """Bucket counts for local stores. ``official_history_coverage`` is always false."""
    root = Path(data_dir)
    rows: list[dict] = []
    minute = root / _MINUTE_DB
    if minute.is_file():
        rows.extend(_minute_rows(minute, timeframes))
    native = root / _TF_DB
    if native.is_file():
        rows.extend(_native_rows(native, timeframes))
    spot = root / _SPOT_DB
    if spot.is_file():
        rows.extend(_spot_rows(spot, timeframes))
    return {
        "coverage_identity": LOCAL_STORE_ONLY,
        "binance_historical_audit": BINANCE_HISTORICAL_AUDIT_NOT_RUN,
        "funding_grid": FUNDING_GRID_NOT_CLASSIFIED,
        "funding_pnl": FUNDING_PNL_NOT_COMPUTED,
        "funding": _funding_spans(root / _FUNDING_DB),
        "rows": rows,
    }


def _refused(reason: str) -> Annualization:
    return Annualization(False, ANNUALIZATION_NOT_APPLICABLE, reason, None)


def _empty_series(minutes: int, source: OHLCVSeries) -> OHLCVSeries:
    empty_i = np.array([], dtype=np.int64)
    empty_f = np.array([], dtype=np.float64)
    return OHLCVSeries(
        empty_i,
        empty_f,
        empty_f,
        empty_f,
        empty_f,
        empty_f,
        timeframe_minutes=minutes,
        quote_volume=empty_f if source.quote_volume is not None else None,
        taker_buy_volume=empty_f if source.taker_buy_volume is not None else None,
        session=np.array([], dtype=object) if source.session is not None else None,
        spread=empty_f if source.spread is not None else None,
    )


def _aggregate(series: OHLCVSeries, keep: list[tuple[int, int]], minutes: int) -> OHLCVSeries:
    target_ms = minutes * MINUTE_MS
    opens, highs, lows, closes, volumes, stamps = [], [], [], [], [], []
    for start, end in keep:
        stamps.append(int(series.ts[start] // target_ms) * target_ms)
        opens.append(float(series.open[start]))
        highs.append(float(np.max(series.high[start:end])))
        lows.append(float(np.min(series.low[start:end])))
        closes.append(float(series.close[end - 1]))
        volumes.append(float(np.sum(series.volume[start:end])))
    def optional(name: str, reduce):
        values = getattr(series, name)
        if values is None:
            return None
        return np.array([reduce(values[start:end]) for start, end in keep], dtype=np.float64)

    session = None
    if series.session is not None:
        session = np.array([str(series.session[end - 1]) for _, end in keep], dtype=object)
    return OHLCVSeries(
        ts=np.array(stamps, dtype=np.int64),
        open=np.array(opens, dtype=np.float64),
        high=np.array(highs, dtype=np.float64),
        low=np.array(lows, dtype=np.float64),
        close=np.array(closes, dtype=np.float64),
        volume=np.array(volumes, dtype=np.float64),
        timeframe_minutes=minutes,
        quote_volume=optional("quote_volume", np.sum),
        taker_buy_volume=optional("taker_buy_volume", np.sum),
        session=session,
        spread=optional("spread", np.max),
    )


def _row(source: str, symbol: str, timeframe: int, native: bool, counts: dict[str, int], bars: int) -> dict:
    return {
        "source": source,
        "symbol": symbol,
        "timeframe_minutes": timeframe,
        "native": native,
        "bars": bars,
        "MISSING_BUCKETS": counts["MISSING_BUCKETS"],
        "INCOMPLETE_BUCKETS": counts["INCOMPLETE_BUCKETS"],
        "INCOMPLETE_EDGE_BUCKETS": counts["INCOMPLETE_EDGE_BUCKETS"],
        "COMPLETE_BUCKETS": counts["COMPLETE_BUCKETS"],
        "coverage_identity": LOCAL_STORE_ONLY,
        "official_history_coverage": False,
    }


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _minute_rows(path: Path, timeframes: Sequence[int]) -> list[dict]:
    rows: list[dict] = []
    with _connect(path) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM klines_1m ORDER BY symbol")]
        for symbol in symbols:
            ts = np.array(
                [r[0] for r in conn.execute("SELECT ts FROM klines_1m WHERE symbol=? ORDER BY ts", (symbol,))],
                dtype=np.int64,
            )
            for minutes in timeframes:
                counts = classify_utc_buckets(ts, MINUTE_MS, minutes * MINUTE_MS)
                rows.append(_row("minute_klines_resampled", str(symbol), minutes, False, counts, int(ts.size)))
    return rows


def _native_rows(path: Path, timeframes: Sequence[int]) -> list[dict]:
    wanted = set(timeframes)
    rows: list[dict] = []
    with _connect(path) as conn:
        pairs = conn.execute(
            "SELECT DISTINCT symbol, timeframe_minutes FROM klines_tf ORDER BY symbol, timeframe_minutes"
        ).fetchall()
        for symbol, minutes in pairs:
            if int(minutes) not in wanted:
                continue
            ts = np.array(
                [
                    r[0]
                    for r in conn.execute(
                        "SELECT ts FROM klines_tf WHERE symbol=? AND timeframe_minutes=? ORDER BY ts",
                        (symbol, int(minutes)),
                    )
                ],
                dtype=np.int64,
            )
            step = int(minutes) * MINUTE_MS
            counts = classify_utc_buckets(ts, step, step)
            rows.append(_row("timeframe_klines", str(symbol), int(minutes), True, counts, int(ts.size)))
    return rows


def _spot_rows(path: Path, timeframes: Sequence[int]) -> list[dict]:
    rows: list[dict] = []
    with _connect(path) as conn:
        for minutes in timeframes:
            label = _SPOT_TIMEFRAMES.get(int(minutes))
            if label is None:
                continue
            pairs = conn.execute(
                "SELECT DISTINCT symbol FROM ohlcv_history WHERE timeframe=? ORDER BY symbol",
                (label,),
            ).fetchall()
            for (symbol,) in pairs:
                stamps = [
                    r[0]
                    for r in conn.execute(
                        "SELECT ts FROM ohlcv_history WHERE symbol=? AND timeframe=? ORDER BY ts",
                        (symbol, label),
                    )
                ]
                ts = np.array([_iso_ms(stamp) for stamp in stamps], dtype=np.int64)
                step = int(minutes) * MINUTE_MS
                counts = classify_utc_buckets(ts, step, step)
                rows.append(_row("ohlcv_v2_spot", str(symbol), int(minutes), True, counts, int(ts.size)))
    return rows


def _funding_spans(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with _connect(path) as conn:
        found = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='funding_rates'"
        ).fetchone()
        if found is None:
            return []
        return [
            {"symbol": symbol, "count": int(count), "start_ts": int(start), "end_ts": int(end)}
            for symbol, count, start, end in conn.execute(
                "SELECT symbol, COUNT(*), MIN(funding_time), MAX(funding_time) "
                "FROM funding_rates GROUP BY symbol ORDER BY symbol"
            )
        ]


def _iso_ms(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    elapsed = parsed.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return elapsed.days * 86_400_000 + elapsed.seconds * 1000 + elapsed.microseconds // 1000
