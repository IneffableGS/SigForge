"""Binance Data Vision daily files for USDⓈ-M futures (OI-36): metrics and bookDepth.

Official, checksummed, free daily dumps (https://data.binance.vision), published
about T+1..T+2. Used for research and as a cross-check of the REST-accumulated
``derivatives_history.db``; nothing here feeds a live decision.

* ``metrics`` (5-minute rows): open interest, top-trader / account long-short
  ratios, taker buy/sell volume ratio. Vision labels a row with ``create_time``
  5 minutes **before** the REST ``openInterestHist.timestamp`` of the same value
  (BTCUSDT 2026-10-24: 288/288 equal after +5 min, 0/288 without), so rows are
  stored at ``create_time + METRICS_SHIFT_MS`` on the REST convention.
* ``bookDepth`` (a snapshot about every 30 s, cumulative depth at +-0.2..5 % of
  mid): the first snapshot of each 5-minute bucket at ``DEPTH_LEVELS`` is kept,
  enough for liquidity / execution-cost research at a bounded size.

Every zip is verified against its ``.CHECKSUM`` (sha256) before parsing.
"""
from __future__ import annotations

import csv
import hashlib
import io
import sqlite3
import zipfile
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BASE_URL = "https://data.binance.vision/data/futures/um/daily"
KINDS = ("metrics", "bookDepth")
METRICS_SHIFT_MS = 300_000
DEPTH_LEVELS = ("-2.00", "-1.00", "-0.20", "0.20", "1.00", "2.00")
DEPTH_BUCKET_MS = 300_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS metrics_5m (
    symbol TEXT NOT NULL, ts_ms INTEGER NOT NULL,
    sum_open_interest REAL, sum_open_interest_value REAL,
    count_toptrader_long_short_ratio REAL, sum_toptrader_long_short_ratio REAL,
    count_long_short_ratio REAL, sum_taker_long_short_vol_ratio REAL,
    PRIMARY KEY (symbol, ts_ms)
);
CREATE TABLE IF NOT EXISTS book_depth_5m (
    symbol TEXT NOT NULL, ts_ms INTEGER NOT NULL, percentage TEXT NOT NULL,
    depth REAL NOT NULL, notional REAL NOT NULL,
    PRIMARY KEY (symbol, ts_ms, percentage)
);
CREATE TABLE IF NOT EXISTS files (
    kind TEXT NOT NULL, symbol TEXT NOT NULL, day TEXT NOT NULL,
    sha256 TEXT NOT NULL, rows INTEGER NOT NULL, fetched_at TEXT NOT NULL,
    PRIMARY KEY (kind, symbol, day)
);
"""

_METRIC_COLUMNS = ("sum_open_interest", "sum_open_interest_value", "count_toptrader_long_short_ratio",
                   "sum_toptrader_long_short_ratio", "count_long_short_ratio", "sum_taker_long_short_vol_ratio")


class ChecksumMismatch(ValueError):
    pass


class FileMissing(LookupError):
    """The day's file is not (yet) published."""


def file_url(kind: str, symbol: str, day: date) -> str:
    return f"{BASE_URL}/{kind}/{symbol}/{symbol}-{kind}-{day.isoformat()}.zip"


# Monthly history (historical holdout of the two-stage evaluation, CHG-2026-11-015). The
# bucket keeps perpetuals that were delisted or renamed (MATICUSDT, FTMUSDT, ...), which
# exchangeInfo no longer lists.
MONTHLY_BASE_URL = "https://data.binance.vision/data/futures/um/monthly"
LISTING_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"


def monthly_file_url(kind: str, symbol: str, month: str) -> str:
    """``kind`` is ``klines`` (1d bars) or ``fundingRate``; ``month`` is ``YYYY-MM``."""
    if kind == "klines":
        return f"{MONTHLY_BASE_URL}/klines/{symbol}/1d/{symbol}-1d-{month}.zip"
    if kind == "fundingRate":
        return f"{MONTHLY_BASE_URL}/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"
    raise ValueError(f"unknown monthly kind {kind!r}")


def daily_kline_url(symbol: str, day: date) -> str:
    """Daily 1d-bar file; fills days missing from a truncated monthly file (2022-02 / 2022-04 for ~48 perpetuals)."""
    return f"{BASE_URL}/klines/{symbol}/1d/{symbol}-1d-{day.isoformat()}.zip"


def parse_klines_1d(zip_bytes: bytes, symbol: str) -> list[tuple]:
    """``(symbol, day, close, quote_volume)`` per 1d bar; files before 2022 have no header row."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as fh:
            rows = list(csv.reader(io.TextIOWrapper(fh, encoding="utf-8")))
    out = []
    for r in rows:
        if not r or not r[0].strip().isdigit():
            continue  # header
        day = datetime.fromtimestamp(int(r[0]) / 1000, tz=timezone.utc).date().isoformat()
        out.append((symbol, day, float(r[4]), float(r[7])))
    return out


def kline_file_url(market: str, symbol: str, interval: str, period: str) -> str:
    """``market`` "spot" or "um"; ``period`` "YYYY-MM" (monthly file) or "YYYY-MM-DD" (daily file)."""
    if market not in ("spot", "um"):
        raise ValueError(f"unknown market {market!r}")
    base = "https://data.binance.vision/data/" + ("spot" if market == "spot" else "futures/um")
    freq = "monthly" if len(period) == 7 else "daily"
    return f"{base}/{freq}/klines/{symbol}/{interval}/{symbol}-{interval}-{period}.zip"


def parse_klines(zip_bytes: bytes, symbol: str) -> list[tuple]:
    """``(symbol, open_time_ms, close, volume, taker_buy_volume)`` per bar (base-asset volumes).

    Spot files from 2025-01-01 stamp bars in microseconds; they are normalized to milliseconds.
    """
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as fh:
            rows = list(csv.reader(io.TextIOWrapper(fh, encoding="utf-8")))
    out = []
    for r in rows:
        if not r or not r[0].strip().isdigit():
            continue  # header
        stamp = int(r[0])
        if stamp >= 10**14:  # microseconds
            stamp //= 1000
        out.append((symbol, stamp, float(r[4]), float(r[5]), float(r[9])))
    return out


def parse_funding_rates(zip_bytes: bytes, symbol: str) -> list[tuple]:
    """``(symbol, funding_time_ms, rate)`` per settlement."""
    return [(symbol, int(r["calc_time"]), float(r["last_funding_rate"])) for r in _csv_rows(zip_bytes)
            if r.get("calc_time") and r.get("last_funding_rate") not in (None, "")]


def list_vision_symbols(get: Callable[[str], tuple[int, bytes]], prefix: str) -> list[str]:
    """Symbol directories under ``prefix`` (e.g. ``data/futures/um/monthly/klines/``), all pages."""
    import re

    symbols: list[str] = []
    marker = ""
    while True:
        status, body = get(f"{LISTING_URL}?delimiter=/&prefix={prefix}" + (f"&marker={marker}" if marker else ""))
        if status != 200:
            raise OSError(f"HTTP {status} listing {prefix}")
        text = body.decode("utf-8")
        found = [p[len(prefix):].rstrip("/") for p in re.findall(r"<Prefix>([^<]+)</Prefix>", text)
                 if p.startswith(prefix) and p != prefix]
        symbols.extend(found)
        if "<IsTruncated>true</IsTruncated>" not in text or not found:
            return sorted(set(symbols))
        next_marker = re.search(r"<NextMarker>([^<]+)</NextMarker>", text)
        marker = next_marker.group(1) if next_marker else prefix + found[-1] + "/"


def _utc_ms(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)


def _float(text: str) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _csv_rows(zip_bytes: bytes) -> list[dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as fh:
            return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")))


def parse_metrics(zip_bytes: bytes, symbol: str) -> list[tuple]:
    """Rows on the REST timestamp; a non-positive open interest (impossible) is stored as NULL.

    2026-10-15 shows why: 10:55-18:00 UTC of that day's file disagree with REST for
    all 20 symbols, 139 rows with OI = 0 (cross_check_open_interest lists such days).
    """
    out = []
    for r in _csv_rows(zip_bytes):
        ts = _utc_ms(r["create_time"]) + METRICS_SHIFT_MS
        values = [_float(r.get(c)) for c in _METRIC_COLUMNS]
        if values[0] is not None and values[0] <= 0:
            values[0] = values[1] = None
        out.append((symbol, ts, *values))
    return out


def parse_book_depth(zip_bytes: bytes, symbol: str) -> list[tuple]:
    """First snapshot per 5-minute bucket, at DEPTH_LEVELS only."""
    rows = sorted(_csv_rows(zip_bytes), key=lambda r: r["timestamp"])
    first_ts: dict[int, int] = {}
    out = []
    for r in rows:
        if r["percentage"] not in DEPTH_LEVELS:
            continue
        ts = _utc_ms(r["timestamp"])
        bucket = ts - ts % DEPTH_BUCKET_MS
        if first_ts.setdefault(bucket, ts) != ts:
            continue
        depth, notional = _float(r["depth"]), _float(r["notional"])
        if depth is None or notional is None:
            continue
        out.append((symbol, bucket, r["percentage"], depth, notional))
    return out


def verified_zip(get: Callable[[str], tuple[int, bytes]], url: str) -> bytes:
    status, body = get(url)
    if status == 404:
        raise FileMissing(url)
    if status != 200:
        raise OSError(f"HTTP {status} for {url}")
    c_status, checksum = get(url + ".CHECKSUM")
    if c_status != 200:
        raise OSError(f"HTTP {c_status} for {url}.CHECKSUM")
    expected = checksum.decode("utf-8").split()[0].lower()
    actual = hashlib.sha256(body).hexdigest()
    if actual != expected:
        raise ChecksumMismatch(f"{url}: sha256 {actual} != {expected}")
    return body


class VisionStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def has_file(self, kind: str, symbol: str, day: date) -> bool:
        with sqlite3.connect(self.path) as conn:
            return conn.execute("SELECT 1 FROM files WHERE kind=? AND symbol=? AND day=?",
                                (kind, symbol, day.isoformat())).fetchone() is not None

    def save(self, kind: str, symbol: str, day: date, sha256: str, rows: list[tuple]) -> None:
        table, width = ("metrics_5m", 8) if kind == "metrics" else ("book_depth_5m", 5)
        with sqlite3.connect(self.path) as conn:
            conn.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * width)})", rows)
            conn.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?)",
                         (kind, symbol, day.isoformat(), sha256, len(rows), datetime.now(timezone.utc).isoformat()))


def sync(store: VisionStore, symbols: Iterable[str], *, days: int, kinds: Iterable[str] = KINDS,
         get: Callable[[str], tuple[int, bytes]], today: date | None = None) -> dict[str, Any]:
    """Fetch every missing (kind, symbol, day) in [today - days, today - 1]."""
    today = today or datetime.now(timezone.utc).date()
    report: dict[str, Any] = {"saved": 0, "already": 0, "not_published": 0, "errors": []}
    for kind in kinds:
        parse = parse_metrics if kind == "metrics" else parse_book_depth
        for symbol in symbols:
            for back in range(days, 0, -1):
                day = today - timedelta(days=back)
                if store.has_file(kind, symbol, day):
                    report["already"] += 1
                    continue
                url = file_url(kind, symbol, day)
                try:
                    body = verified_zip(get, url)
                    store.save(kind, symbol, day, hashlib.sha256(body).hexdigest(), parse(body, symbol))
                    report["saved"] += 1
                except FileMissing:
                    report["not_published"] += 1
                except Exception as exc:  # noqa: BLE001 - one bad file must not stop the rest
                    report["errors"].append(f"{kind}/{symbol}/{day}: {type(exc).__name__}: {exc}"[:300])
    return report


def cross_check_open_interest(store: VisionStore, derivatives_db: str | Path) -> dict[str, Any]:
    """Compare Vision OI with the REST-accumulated series at equal timestamps."""
    if not Path(derivatives_db).is_file():
        return {"pairs": 0}
    pairs = exact = 0
    worst = 0.0
    mismatch_days: dict[str, int] = {}
    import json

    with sqlite3.connect(f"file:{Path(derivatives_db).as_posix()}?mode=ro", uri=True) as rest, \
            sqlite3.connect(store.path) as vis:
        for symbol, ts, oi in vis.execute("SELECT symbol, ts_ms, sum_open_interest FROM metrics_5m"):
            row = rest.execute("SELECT payload FROM derivative_points WHERE series='open_interest' AND symbol=? "
                               "AND period='5m' AND ts=?", (symbol, ts)).fetchone()
            if row is None or oi is None:
                continue
            mine = float(json.loads(row[0])["sumOpenInterest"])
            pairs += 1
            rel = abs(mine - oi) / mine if mine else 0.0
            exact += rel < 1e-9
            worst = max(worst, rel)
            if rel >= 1e-9:
                day = datetime.fromtimestamp(ts / 1000, timezone.utc).date().isoformat()
                mismatch_days[day] = mismatch_days.get(day, 0) + 1
    return {"pairs": pairs, "exact": exact, "max_rel_diff": worst, "mismatch_days": mismatch_days}
