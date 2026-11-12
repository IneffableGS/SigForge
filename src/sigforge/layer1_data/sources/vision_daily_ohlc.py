"""Daily open / high / low / volume of the USDT-M perpetuals, next to the daily close store (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-072). Research data only.

``<data>/research/universe100/perp_daily.db`` keeps the close and the quote volume of every 1d bar and no file
bytes. This module reads the same Binance Data Vision files again and keeps the other columns of the bar in a
store of its own, ``perp_daily_ohlc.db``; the parsers of the close store are locked by preregistered units and
are not touched.

A row is stored only when its close and quote volume equal the close store's bar for that symbol and day: the
two stores then describe the same bar, and a file Binance republished since cannot mix two versions of history.
Rows that differ are counted and left out.

The taker-buy columns are stored because the files carry them, but no operator set reads them: order flow from
the bar files reaches back to each contract's listing and has never been used by research, so it stays untouched
until a preregistered plan says how it is split and used.
"""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timezone

OHLC_DB = "perp_daily_ohlc.db"
OHLC_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_ohlc (
    symbol TEXT, day TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, quote_volume REAL,
    trades INTEGER, taker_buy_volume REAL, taker_buy_quote_volume REAL, PRIMARY KEY (symbol, day));
CREATE TABLE IF NOT EXISTS files (
    kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, stored INTEGER, differing INTEGER,
    PRIMARY KEY (kind, symbol, period));
"""
KIND_MONTHLY, KIND_DAILY, KIND_REST = "klines", "klines_daily", "klines_rest"
RELATIVE_TOLERANCE = 1e-12
Row = tuple  # (symbol, day, open, high, low, close, volume, quote_volume, trades, taker_buy_volume, taker_buy_quote_volume)


def _day(stamp_ms: int) -> str:
    return datetime.fromtimestamp(stamp_ms / 1000, tz=timezone.utc).date().isoformat()


def _row(symbol: str, fields: list) -> Row:
    stamp = int(fields[0])
    if stamp >= 10**14:  # microseconds
        stamp //= 1000
    return (symbol, _day(stamp), float(fields[1]), float(fields[2]), float(fields[3]), float(fields[4]),
            float(fields[5]), float(fields[7]), int(float(fields[8])), float(fields[9]), float(fields[10]))


def parse_klines_1d_ohlc(zip_bytes: bytes, symbol: str) -> list[Row]:
    """Every 1d bar of a Data Vision kline file with all its columns; files before 2022 have no header row."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as fh:
            rows = list(csv.reader(io.TextIOWrapper(fh, encoding="utf-8")))
    return [_row(symbol, r) for r in rows if r and r[0].strip().isdigit() and len(r) >= 11]


def parse_rest_klines_ohlc(body: bytes, symbol: str, days: Iterable[str]) -> list[Row]:
    """The bars of a public REST ``klines`` answer (1d) that fall on ``days``."""
    wanted = set(days)
    try:
        payload = json.loads(body)
    except ValueError:
        return []
    rows = [_row(symbol, r) for r in payload if isinstance(r, list) and len(r) >= 11]
    return [r for r in rows if r[1] in wanted]


def well_formed(row: Row) -> bool:
    """low <= open, close <= high, positive prices, non-negative volumes, taker buys within the totals."""
    _, _, open_, high, low, close, volume, quote, trades, taker, taker_quote = row
    values = (open_, high, low, close, volume, quote, taker, taker_quote)
    if not all(math.isfinite(v) for v in values) or min(open_, high, low, close) <= 0:
        return False
    if not low <= min(open_, close) or not max(open_, close) <= high:
        return False
    return volume >= 0 and quote >= 0 and trades >= 0 and 0 <= taker <= volume * (1 + 1e-9) and 0 <= taker_quote <= quote * (1 + 1e-9)


def _same(a: float, b: float) -> bool:
    return a == b or abs(a - b) <= RELATIVE_TOLERANCE * max(abs(a), abs(b))


def consistent_rows(rows: Iterable[Row], bars: Mapping[str, tuple[float, float]]) -> tuple[list[Row], int]:
    """The rows that are well formed and whose close and quote volume equal the close store's bar of that day
    (``bars``: day -> (close, quote_volume)), and how many were left out."""
    kept: list[Row] = []
    dropped = 0
    for row in rows:
        known = bars.get(row[1])
        if known is not None and well_formed(row) and _same(row[5], known[0]) and _same(row[7], known[1]):
            kept.append(row)
        else:
            dropped += 1
    return kept, dropped


def months_of(days: Iterable[str]) -> dict[str, list[str]]:
    """``YYYY-MM`` -> the days of that month, sorted."""
    out: dict[str, list[str]] = {}
    for day in sorted(set(days)):
        out.setdefault(day[:7], []).append(day)
    return out


def day_start_ms(day: str) -> int:
    d = date.fromisoformat(day)
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
