"""Strictly read-only (``mode=ro``) local SQLite loader for perpetual klines & funding rates.

Reads:
- ``<data_dir>/research/studies/minute_klines.db`` (1m USDT-M perpetual OHLCV, strictly bucketed
  into complete 15m / 1h / 4h bars; incomplete buckets are dropped, never repaired)
- ``<data_dir>/research/universe100/derivatives.db`` (real historical ``funding_rates``)
- ``<data_dir>/research/universe100/perp_daily.db`` (``contract_types`` for non-crypto hygiene)

Never writes to any database, never modifies schemas, and opens every SQLite file with ``mode=ro``
and ``PRAGMA query_only=ON``.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.indicators.bar_integrity import classify_utc_buckets
from sigforge.indicators.series import MINUTE_MS, OHLCVSeries

MINUTE_DB_RELPATH = Path("research") / "studies" / "minute_klines.db"
FUNDING_DB_RELPATH = Path("research") / "universe100" / "derivatives.db"
CONTRACT_TYPES_DB_RELPATH = Path("research") / "universe100" / "perp_daily.db"


@dataclass(frozen=True)
class LocalPerpetualDataset:
    """Read-only bundle of aligned perpetual OHLCV series, real funding settlements, and contract types."""

    bars_by_symbol: dict[str, OHLCVSeries]
    funding_by_symbol: dict[str, tuple[tuple[int, float], ...]]
    contract_types: dict[str, tuple[str | None, str | None]]
    bucket_audit: dict[str, dict[str, int]]
    store_paths: dict[str, Path]


def _ro_connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def iso_day_to_utc_ms(day_str: str, *, end_of_day: bool = False) -> int:
    """Convert ``YYYY-MM-DD`` to UTC epoch milliseconds."""
    dt = datetime.fromisoformat(f"{day_str[:10]}T00:00:00+00:00").astimezone(timezone.utc)
    base = int(dt.timestamp() * 1000)
    return base + 86_400_000 - 1 if end_of_day else base


def _load_resampled_klines_from_minute_db(
    conn: sqlite3.Connection,
    symbol: str,
    timeframe_minutes: int,
    *,
    start_ts_ms: int | None = None,
    end_ts_ms: int | None = None,
) -> tuple[OHLCVSeries, dict[str, int]]:
    """Aggregate complete UTC ``timeframe_minutes`` buckets directly from ``klines_1m`` (mode=ro).

    Strictly enforces complete buckets (``COUNT(*) == timeframe_minutes``) with exact open at
    ``ts % step_ms == 0`` and exact close at ``ts % step_ms == step_ms - 60_000``.
    Incomplete buckets are dropped, matching ``bar_integrity.strict_resample_ohlcv``.
    """
    tf = int(timeframe_minutes)
    step_ms = tf * MINUTE_MS
    last_offset = step_ms - MINUTE_MS

    clauses = ["symbol = ?"]
    params: list[Any] = [symbol]
    if start_ts_ms is not None:
        clauses.append("ts >= ?")
        params.append(int(start_ts_ms))
    if end_ts_ms is not None:
        clauses.append("ts <= ?")
        params.append(int(end_ts_ms))

    sql = f"""
    SELECT
        (ts / {step_ms}) * {step_ms} AS bucket_ts,
        COUNT(*) AS n_1m,
        MAX(CASE WHEN ts % {step_ms} = 0 THEN open END) AS b_open,
        MAX(high) AS b_high,
        MIN(low) AS b_low,
        MAX(CASE WHEN ts % {step_ms} = {last_offset} THEN close END) AS b_close,
        SUM(volume) AS b_vol,
        SUM(quote_volume) AS b_qvol
    FROM klines_1m
    WHERE {' AND '.join(clauses)}
    GROUP BY bucket_ts
    ORDER BY bucket_ts ASC
    """
    raw_rows = conn.execute(sql, params).fetchall()
    complete: list[tuple[int, float, float, float, float, float, float]] = []
    dropped_incomplete = 0
    for row in raw_rows:
        bts, cnt, op, hi, lo, cl, vol, qvol = row
        if int(cnt) != tf or op is None or cl is None:
            dropped_incomplete += 1
            continue
        complete.append((int(bts), float(op), float(hi), float(lo), float(cl), float(vol or 0.0), float(qvol or 0.0)))

    if not complete:
        empty_i = np.array([], dtype=np.int64)
        empty_f = np.array([], dtype=np.float64)
        return (
            OHLCVSeries(empty_i, empty_f, empty_f, empty_f, empty_f, empty_f, timeframe_minutes=tf, quote_volume=empty_f),
            {"COMPLETE_BUCKETS": 0, "DROPPED_INCOMPLETE_BUCKETS": dropped_incomplete, "MISSING_BUCKETS": 0},
        )

    arr = np.asarray(complete, dtype=np.float64)
    ts_arr = arr[:, 0].astype(np.int64)
    bucket_counts = classify_utc_buckets(ts_arr, step_ms, step_ms)
    bucket_counts["DROPPED_INCOMPLETE_BUCKETS"] = dropped_incomplete

    ser = OHLCVSeries(
        ts=ts_arr,
        open=arr[:, 1],
        high=arr[:, 2],
        low=arr[:, 3],
        close=arr[:, 4],
        volume=arr[:, 5],
        timeframe_minutes=tf,
        quote_volume=arr[:, 6],
    )
    return ser, bucket_counts


def slice_dataset_window(
    dataset: LocalPerpetualDataset,
    *,
    start_ts_ms: int | None = None,
    end_ts_ms: int | None = None,
    symbols: Sequence[str] | None = None,
) -> LocalPerpetualDataset:
    """Return an in-memory sub-window of ``dataset`` without re-reading SQLite."""
    target_syms = (
        [str(s).strip().upper() for s in symbols]
        if symbols is not None
        else sorted(dataset.bars_by_symbol.keys())
    )
    bars_out: dict[str, OHLCVSeries] = {}
    fund_out: dict[str, tuple[tuple[int, float], ...]] = {}
    for sym in target_syms:
        ser = dataset.bars_by_symbol.get(sym)
        if ser is None or len(ser) == 0:
            continue
        lo_idx = int(np.searchsorted(ser.ts, int(start_ts_ms), side="left")) if start_ts_ms is not None else 0
        hi_idx = int(np.searchsorted(ser.ts, int(end_ts_ms), side="right")) if end_ts_ms is not None else len(ser)
        bars_out[sym] = ser.slice(lo_idx, hi_idx)

        f_rows = dataset.funding_by_symbol.get(sym, ())
        if start_ts_ms is not None or end_ts_ms is not None:
            f_rows = tuple(
                (t, r)
                for t, r in f_rows
                if (start_ts_ms is None or t >= int(start_ts_ms))
                and (end_ts_ms is None or t <= int(end_ts_ms) + 86_400_000)
            )
        fund_out[sym] = f_rows

    return LocalPerpetualDataset(
        bars_by_symbol=bars_out,
        funding_by_symbol=fund_out,
        contract_types=dataset.contract_types,
        bucket_audit=dataset.bucket_audit,
        store_paths=dataset.store_paths,
    )


def load_local_perpetual_dataset(
    data_dir: Path | str,
    symbols: Sequence[str],
    *,
    timeframe_minutes: int = 60,
    start_ts_ms: int | None = None,
    end_ts_ms: int | None = None,
) -> LocalPerpetualDataset:
    """Load real local USDT-M perpetual OHLCV, funding rates, and contract metadata strictly ``mode=ro``."""
    root = Path(data_dir)
    minute_db = root / MINUTE_DB_RELPATH
    funding_db = root / FUNDING_DB_RELPATH
    contract_db = root / CONTRACT_TYPES_DB_RELPATH
    if not minute_db.is_file():
        raise FileNotFoundError(f"missing local minute_klines.db at {minute_db}")

    norm_syms = [str(s).strip().upper() for s in symbols if str(s).strip()]
    bars_by_symbol: dict[str, OHLCVSeries] = {}
    bucket_audit: dict[str, dict[str, int]] = {}
    with closing(_ro_connect(minute_db)) as conn:
        for sym in norm_syms:
            ser, audit = _load_resampled_klines_from_minute_db(
                conn,
                sym,
                timeframe_minutes,
                start_ts_ms=start_ts_ms,
                end_ts_ms=end_ts_ms,
            )
            bars_by_symbol[sym] = ser
            bucket_audit[sym] = audit

    funding_by_symbol: dict[str, tuple[tuple[int, float], ...]] = {sym: () for sym in norm_syms}
    if funding_db.is_file():
        with closing(_ro_connect(funding_db)) as fconn:
            for sym in norm_syms:
                rows = fconn.execute(
                    "SELECT funding_time, rate FROM funding_rates WHERE symbol = ? ORDER BY funding_time ASC",
                    (sym,),
                ).fetchall()
                funding_by_symbol[sym] = tuple((int(r[0]), float(r[1])) for r in rows)

    contract_types: dict[str, tuple[str | None, str | None]] = {}
    if contract_db.is_file():
        with closing(_ro_connect(contract_db)) as pconn:
            tables = {str(r[0]) for r in pconn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "contract_types" in tables:
                for sym, ct, ut in pconn.execute("SELECT symbol, contract_type, underlying_type FROM contract_types"):
                    contract_types[str(sym).strip().upper()] = (
                        str(ct) if ct is not None else None,
                        str(ut) if ut is not None else None,
                    )

    store_paths: dict[str, Path] = {"minute_klines_db": minute_db}
    if funding_db.is_file():
        store_paths["derivatives_funding_db"] = funding_db
    if contract_db.is_file():
        store_paths["perp_daily_contracts_db"] = contract_db

    return LocalPerpetualDataset(
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        contract_types=contract_types,
        bucket_audit=bucket_audit,
        store_paths=store_paths,
    )


__all__ = [
    "CONTRACT_TYPES_DB_RELPATH",
    "FUNDING_DB_RELPATH",
    "LocalPerpetualDataset",
    "MINUTE_DB_RELPATH",
    "iso_day_to_utc_ms",
    "load_local_perpetual_dataset",
    "slice_dataset_window",
]
