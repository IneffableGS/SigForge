"""Daily accumulation of Binance futures series that the exchange keeps only ~30 days.

Open interest, taker buy/sell volume and the global long/short account ratio are
served by ``/futures/data/*`` for the last ~30 days only, so history that is not
collected is lost for good. A daily run pulls everything after the newest stored
point (the whole window on the first run) and upserts it, which makes the job
idempotent and lets one run fill whatever a missed run (host asleep, network
down) left open, as long as it is within the retention window. Funding rates
have long public history and are paged forward from the newest stored one.

Points are stored as received (raw JSON payload) and keyed by
(series, symbol, period, timestamp). Gaps are reported, never filled.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path

FIVE_MIN_MS = 5 * 60_000
DAY_MS = 24 * 3_600_000
RETENTION_MS = 30 * DAY_MS
# Binance rejects a startTime 30 days back (code -1130); 29 days is accepted.
REQUEST_WINDOW_MS = 29 * DAY_MS
PAGE_LIMIT = 500
FUNDING_PAGE_LIMIT = 1000
FUNDING_BACKFILL_MS = 365 * DAY_MS
FUNDING_PATH = "/fapi/v1/fundingRate"

PERISHABLE_SERIES: dict[str, str] = {
    "open_interest": "/futures/data/openInterestHist",
    "taker_ratio": "/futures/data/takerlongshortRatio",
    "global_long_short": "/futures/data/globalLongShortAccountRatio",
}

FetchJson = Callable[[str, dict], Awaitable[list[dict]]]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS derivative_points (
    series TEXT NOT NULL,
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    ts INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (series, symbol, period, ts)
);
CREATE TABLE IF NOT EXISTS funding_rates (
    symbol TEXT NOT NULL,
    funding_time INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (symbol, funding_time)
);
"""


def _timestamp(row: dict, key: str) -> int:
    try:
        return int(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"row without a valid {key}: {row!r}") from exc


class DerivativeHistoryStore:
    def __init__(self, path: str | Path) -> None:
        self._path = str(path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    def upsert_points(self, series: str, symbol: str, period: str, rows: list[dict]) -> int:
        values = [
            (series, symbol, period, _timestamp(row, "timestamp"), json.dumps(row, sort_keys=True))
            for row in rows
        ]
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO derivative_points VALUES (?, ?, ?, ?, ?)", values
            )
        return len(values)

    def upsert_funding(self, symbol: str, rows: list[dict]) -> int:
        values = [
            (symbol, _timestamp(row, "fundingTime"), json.dumps(row, sort_keys=True)) for row in rows
        ]
        with sqlite3.connect(self._path) as conn:
            conn.executemany("INSERT OR REPLACE INTO funding_rates VALUES (?, ?, ?)", values)
        return len(values)

    def latest_ts(self, series: str, symbol: str, period: str) -> int | None:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT MAX(ts) FROM derivative_points WHERE series=? AND symbol=? AND period=?",
                (series, symbol, period),
            ).fetchone()
        return row[0]

    def latest_funding_time(self, symbol: str) -> int | None:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT MAX(funding_time) FROM funding_rates WHERE symbol=?", (symbol,)
            ).fetchone()
        return row[0]

    def count(self, series: str, symbol: str, period: str = "5m") -> int:
        with sqlite3.connect(self._path) as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM derivative_points WHERE series=? AND symbol=? AND period=?",
                (series, symbol, period),
            ).fetchone()[0]

    def funding_count(self, symbol: str) -> int:
        with sqlite3.connect(self._path) as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM funding_rates WHERE symbol=?", (symbol,)
            ).fetchone()[0]

    def gaps(self, series: str, symbol: str, period: str, *, step_ms: int = FIVE_MIN_MS) -> list[tuple[int, int]]:
        """(previous ts, next ts) pairs further apart than one step."""
        with sqlite3.connect(self._path) as conn:
            stamps = [
                r[0]
                for r in conn.execute(
                    "SELECT ts FROM derivative_points WHERE series=? AND symbol=? AND period=? ORDER BY ts",
                    (series, symbol, period),
                )
            ]
        return [(a, b) for a, b in zip(stamps, stamps[1:]) if b - a > step_ms]


async def _collect_window(
    fetch_json: FetchJson, path: str, symbol: str, period: str, start_ms: int, end_ms: int
) -> list[dict]:
    rows: dict[int, dict] = {}
    span = PAGE_LIMIT * FIVE_MIN_MS
    cursor = start_ms
    while cursor <= end_ms:
        window_end = min(cursor + span - 1, end_ms)
        page = await fetch_json(
            path,
            {"symbol": symbol, "period": period, "limit": PAGE_LIMIT,
             "startTime": cursor, "endTime": window_end},
        )
        for row in page:
            rows[_timestamp(row, "timestamp")] = row
        cursor = window_end + 1
    return [rows[t] for t in sorted(rows)]


async def _collect_funding(fetch_json: FetchJson, symbol: str, start_ms: int, now_ms: int) -> list[dict]:
    rows: dict[int, dict] = {}
    cursor = start_ms
    while cursor <= now_ms:
        page = await fetch_json(
            FUNDING_PATH, {"symbol": symbol, "startTime": cursor, "limit": FUNDING_PAGE_LIMIT}
        )
        if not page:
            break
        for row in page:
            rows[_timestamp(row, "fundingTime")] = row
        newest = max(_timestamp(row, "fundingTime") for row in page)
        if newest < cursor or len(page) < FUNDING_PAGE_LIMIT:
            break
        cursor = newest + 1
    return [rows[t] for t in sorted(rows)]


async def accumulate_symbol(
    symbol: str,
    *,
    store: DerivativeHistoryStore,
    fetch_json: FetchJson,
    now_ms: int,
    period: str = "5m",
) -> dict:
    """Pull every series for one futures symbol; each series fails independently."""
    summary: dict = {"symbol": symbol, "series": {}}
    for series, path in PERISHABLE_SERIES.items():
        last = store.latest_ts(series, symbol, period)
        start = max(now_ms - REQUEST_WINDOW_MS, last + 1 if last is not None else 0)
        try:
            rows = await _collect_window(fetch_json, path, symbol, period, start, now_ms)
            written = store.upsert_points(series, symbol, period, rows)
            summary["series"][series] = {
                "ok": True, "written": written, "stored": store.count(series, symbol, period),
                "gaps": len(store.gaps(series, symbol, period)),
            }
        except Exception as exc:  # noqa: BLE001 - recorded per series, others continue
            summary["series"][series] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    last_funding = store.latest_funding_time(symbol)
    start = last_funding + 1 if last_funding is not None else now_ms - FUNDING_BACKFILL_MS
    try:
        written = store.upsert_funding(symbol, await _collect_funding(fetch_json, symbol, start, now_ms))
        summary["funding"] = {"ok": True, "written": written, "stored": store.funding_count(symbol)}
    except Exception as exc:  # noqa: BLE001
        summary["funding"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return summary
