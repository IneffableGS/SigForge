"""One-minute bars of named USDT-M perpetuals, for a preregistered study that needs them (owner 2026-11-13,
CHG-2026-11-076). Research data only.

The research stores hold daily bars. Minute bars are downloaded only for the contracts a declared study spec
names, from the monthly 1m kline files of Binance Data Vision (sha256 checked against each file's ``.CHECKSUM``
by the downloader), into a store of their own: ``<data>/research/studies/minute_klines.db``.

A bar is kept only when it is well formed (low <= open, close <= high, positive prices, non-negative volume);
anything else is counted and left out, never repaired.
"""
from __future__ import annotations

import csv
import io
import math
import sqlite3
import zipfile
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

MONTHLY_1M_BASE = "https://data.binance.vision/data/futures/um/monthly/klines"
DAILY_1M_BASE = "https://data.binance.vision/data/futures/um/daily/klines"
STORE = "minute_klines.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS klines_1m (
    symbol TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, quote_volume REAL,
    PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files (
    symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, stored INTEGER, malformed INTEGER,
    PRIMARY KEY (symbol, period));
"""
MINUTE_MS = 60_000
Row = tuple  # (symbol, open time in ms, open, high, low, close, volume, quote_volume[, taker_buy_volume])


def ensure_taker_buy_column(db: sqlite3.Connection) -> bool:
    """Idempotently add ``taker_buy_volume REAL`` to an existing ``klines_1m`` table."""
    cols = {str(r[1]) for r in db.execute("PRAGMA table_info(klines_1m)").fetchall()}
    if "taker_buy_volume" not in cols:
        db.execute("ALTER TABLE klines_1m ADD COLUMN taker_buy_volume REAL")
        return True
    return False


def parse_klines_1m(zip_bytes: bytes, symbol: str, *, include_taker_buy: bool = False) -> list[Row]:
    """Every bar of a Data Vision 1m kline file; files before 2022 have no header row."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as fh:
            rows = list(csv.reader(io.TextIOWrapper(fh, encoding="utf-8")))
    out = []
    for r in rows:
        if not r or not r[0].strip().isdigit() or len(r) < 8:
            continue
        stamp = int(r[0])
        if stamp >= 10 ** 14:  # microseconds
            stamp //= 1000
        base = (symbol, stamp, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]), float(r[7]))
        if include_taker_buy:
            tbv_raw = str(r[9]).strip() if len(r) > 9 and r[9] is not None else ""
            tbv = float(tbv_raw) if tbv_raw != "" else None
            out.append((*base, tbv))
        else:
            out.append(base)
    return out


def well_formed(row: Row) -> bool:
    _, stamp, open_, high, low, close, volume, quote = row[:8]
    if stamp % MINUTE_MS or not all(math.isfinite(v) for v in (open_, high, low, close, volume, quote)):
        return False
    if min(open_, high, low, close) <= 0 or volume < 0 or quote < 0:
        return False
    if len(row) >= 9 and row[8] is not None:
        tbv = row[8]
        if not math.isfinite(tbv) or tbv < 0:
            return False
    return low <= min(open_, close) and max(open_, close) <= high


def months(first: str, last: str) -> list[str]:
    """``YYYY-MM`` from the month of ``first`` to the month of ``last`` (ISO days), inclusive."""
    year, month = int(first[:4]), int(first[5:7])
    end = (int(last[:4]), int(last[5:7]))
    out = []
    while (year, month) <= end:
        out.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def days_between(first: date, last: date) -> list[date]:
    """Inclusive UTC calendar dates from ``first`` through ``last``."""
    out: list[date] = []
    cur = first
    while cur <= last:
        out.append(cur)
        cur += timedelta(days=1)
    return out


def monthly_kline_1m_url(symbol: str, period: str) -> str:
    return f"{MONTHLY_1M_BASE}/{symbol}/1m/{symbol}-1m-{period}.zip"


def daily_kline_1m_url(symbol: str, day: date) -> str:
    return f"{DAILY_1M_BASE}/{symbol}/1m/{symbol}-1m-{day.isoformat()}.zip"


def parse_rest_klines_1m(
    raw_rows: Sequence[Sequence[object]],
    symbol: str,
    *,
    include_taker_buy: bool = False,
) -> list[Row]:
    """Parse ``/fapi/v1/klines`` array rows into ``Row`` tuples."""
    out: list[Row] = []
    for r in raw_rows:
        if not r or len(r) < 8:
            continue
        stamp = int(r[0])  # type: ignore[arg-type]
        if stamp >= 10**14:
            stamp //= 1000
        base = (
            symbol,
            stamp,
            float(r[1]),  # type: ignore[arg-type]
            float(r[2]),  # type: ignore[arg-type]
            float(r[3]),  # type: ignore[arg-type]
            float(r[4]),  # type: ignore[arg-type]
            float(r[5]),  # type: ignore[arg-type]
            float(r[7]),  # type: ignore[arg-type]
        )
        if include_taker_buy:
            tbv_raw = str(r[9]).strip() if len(r) > 9 and r[9] is not None else ""
            tbv = float(tbv_raw) if tbv_raw != "" else None
            out.append((*base, tbv))
        else:
            out.append(base)
    return out


def delete_symbols(db: sqlite3.Connection, symbols: Iterable[str]) -> dict[str, dict[str, int]]:
    """Remove all 1m klines and file receipts for ``symbols`` cleanly."""
    removed: dict[str, dict[str, int]] = {}
    for sym in symbols:
        cur_k = db.execute("DELETE FROM klines_1m WHERE symbol = ?", (sym,))
        cur_f = db.execute("DELETE FROM files WHERE symbol = ?", (sym,))
        removed[sym] = {"klines_deleted": int(cur_k.rowcount or 0), "files_deleted": int(cur_f.rowcount or 0)}
    db.commit()
    return removed

