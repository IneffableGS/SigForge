"""Fill trade data into stream-collector gaps, and report what is missing.

The stream collector (``stream_accumulation``) loses whatever arrives while the
host sleeps or a connection is down. Trades can be recovered: Binance serves the
full aggTrade history over REST (``/fapi/v1/aggTrades``), and they are reduced
to the same per-second buy / sell volume, trade count and high / low with the
collector's own ``SecondAggregator``. Best bid / ask cannot be recovered, so
filled rows carry no quote fields.

Filled rows go to a separate store (``stream_1s_fill.db``) with their source,
never into ``stream_1s``: a reader that needs quotes (quote paper fills,
execution-cost measurement) keeps seeing the gap. ``fill_log`` records every
gap interval that was filled, so a second inside a logged interval with no row
had no trades, and a gap is never fetched twice.
"""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.stream_accumulation import SecondAggregator

FAPI = "https://fapi.binance.com"
AGG_TRADES_PATH = "/fapi/v1/aggTrades"
FILL_SOURCE = "binance_fapi_aggtrades"
MIN_GAP_S = 60
PAGE_LIMIT = 1000
WINDOW_MS = 3_600_000 - 1  # startTime/endTime must span less than an hour
PAUSE_S = 0.6  # aggTrades weight 20 against 2400/min

FetchJson = Callable[[str, dict], Awaitable[list[dict]]]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stream_1s_fill (
    symbol TEXT NOT NULL,
    ts_s INTEGER NOT NULL,
    buy_qty REAL NOT NULL, sell_qty REAL NOT NULL, trades INTEGER NOT NULL,
    high REAL, low REAL,
    source TEXT NOT NULL,
    PRIMARY KEY (symbol, ts_s)
);
CREATE TABLE IF NOT EXISTS fill_log (
    symbol TEXT NOT NULL,
    start_s INTEGER NOT NULL,
    end_s INTEGER NOT NULL,
    source TEXT NOT NULL,
    seconds_with_trades INTEGER NOT NULL,
    trades INTEGER NOT NULL,
    filled_at TEXT NOT NULL,
    PRIMARY KEY (symbol, start_s, end_s)
);
"""


def find_gaps(stream_db: str | Path, symbol: str, *, min_gap_s: int = MIN_GAP_S) -> list[tuple[int, int]]:
    """``(start_s, end_s)`` of every run of missing seconds longer than ``min_gap_s``.

    Both bounds are exclusive: the seconds strictly between two recorded rows.
    Only gaps between recorded rows count, so the still-running edge is never one.
    """
    path = Path(stream_db)
    if not path.is_file():
        return []
    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
        seconds = [r[0] for r in conn.execute(
            "SELECT ts_s FROM stream_1s WHERE symbol = ? ORDER BY ts_s", (symbol,))]
    return [(a, b) for a, b in zip(seconds, seconds[1:]) if b - a > min_gap_s]


class GapFillStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self.path)) as conn:
            conn.executescript(_SCHEMA)

    def filled_intervals(self, symbol: str) -> set[tuple[int, int]]:
        with sqlite3.connect(str(self.path)) as conn:
            return {(a, b) for a, b in conn.execute(
                "SELECT start_s, end_s FROM fill_log WHERE symbol = ?", (symbol,))}

    def record(self, symbol: str, gap: tuple[int, int], rows: list[dict], *, source: str) -> None:
        with sqlite3.connect(str(self.path)) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO stream_1s_fill VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(symbol, r["ts_s"], r["buy_qty"], r["sell_qty"], r["trades"], r["high"], r["low"], source)
                 for r in rows],
            )
            conn.execute(
                "INSERT OR REPLACE INTO fill_log VALUES (?, ?, ?, ?, ?, ?, ?)",
                (symbol, gap[0], gap[1], source, len(rows), sum(r["trades"] for r in rows),
                 datetime.now(timezone.utc).isoformat()),
            )

    def load(self, symbol: str, *, start_s: int, end_s: int) -> list[dict]:
        with sqlite3.connect(str(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(
                "SELECT * FROM stream_1s_fill WHERE symbol = ? AND ts_s BETWEEN ? AND ? ORDER BY ts_s",
                (symbol, start_s, end_s))]


async def fetch_gap_trades(fetch_json: FetchJson, symbol: str, gap: tuple[int, int]) -> list[dict]:
    """Every aggTrade with start_s < second < end_s, as collector trade events."""
    start_ms, end_ms = (gap[0] + 1) * 1000, gap[1] * 1000  # [first missing second, end_s)
    events: list[dict] = []
    window_start = start_ms
    while window_start < end_ms:
        window_end = min(window_start + WINDOW_MS, end_ms - 1)
        page = await fetch_json(AGG_TRADES_PATH, {"symbol": symbol, "startTime": window_start,
                                                  "endTime": window_end, "limit": PAGE_LIMIT})
        while page:
            for t in page:
                if start_ms <= int(t["T"]) < end_ms:
                    events.append({"kind": "trade", "symbol": symbol, "ms": int(t["T"]),
                                   "price": float(t["p"]), "qty": float(t["q"]),
                                   "aggressor_sell": bool(t["m"])})
            if len(page) < PAGE_LIMIT or int(page[-1]["T"]) > window_end:
                break
            page = await fetch_json(AGG_TRADES_PATH, {"symbol": symbol, "fromId": int(page[-1]["a"]) + 1,
                                                      "limit": PAGE_LIMIT})
            page = [t for t in page if int(t["T"]) <= window_end]
        window_start = window_end + 1
    return events


def aggregate_trades(events: list[dict]) -> list[dict]:
    agg = SecondAggregator()
    for event in events:
        agg.ingest(event)
    return [{k: row[k] for k in ("ts_s", "buy_qty", "sell_qty", "trades", "high", "low")}
            for row in agg.flush(before_second=2**62)]


async def fill_symbol(
    fetch_json: FetchJson,
    *,
    stream_db: str | Path,
    store: GapFillStore,
    symbol: str,
    max_gaps: int | None = None,
) -> dict[str, Any]:
    done = store.filled_intervals(symbol)
    pending = [g for g in find_gaps(stream_db, symbol) if g not in done]
    if max_gaps is not None:
        pending = pending[:max_gaps]
    filled, trades = 0, 0
    for gap in pending:
        rows = aggregate_trades(await fetch_gap_trades(fetch_json, symbol, gap))
        store.record(symbol, gap, rows, source=FILL_SOURCE)
        filled += 1
        trades += sum(r["trades"] for r in rows)
    return {"symbol": symbol, "gaps_filled": filled, "trades": trades,
            "gaps_already_filled": len(done), "gaps_left": max(0, len(pending) - filled)}


def gap_report(stream_db: str | Path, store: GapFillStore, symbols: list[str], *,
               now: datetime | None = None) -> dict[str, Any]:
    """Per symbol: recorded span, gaps (> MIN_GAP_S), missing minutes, trade fill status."""
    now = now or datetime.now(timezone.utc)
    rows = []
    path = Path(stream_db)
    for symbol in symbols:
        gaps = find_gaps(path, symbol)
        filled = store.filled_intervals(symbol)
        span = None
        if path.is_file():
            with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
                span = conn.execute("SELECT MIN(ts_s), MAX(ts_s) FROM stream_1s WHERE symbol = ?",
                                    (symbol,)).fetchone()
        first, last = span if span else (None, None)
        missing_s = sum(b - a - 1 for a, b in gaps)
        recorded_s = (last - first + 1) if first is not None else 0
        rows.append({
            "symbol": symbol,
            "first_ts": _iso(first), "last_ts": _iso(last),
            "gaps": len(gaps),
            "missing_minutes": round(missing_s / 60, 1),
            "coverage_pct": round(100.0 * (recorded_s - missing_s) / recorded_s, 2) if recorded_s else None,
            "trade_gaps_filled": sum(1 for g in gaps if g in filled),
            "quotes_recoverable": False,
            "longest_gap_minutes": round(max((b - a - 1 for a, b in gaps), default=0) / 60, 1),
        })
    return {"generated_at": now.isoformat(), "min_gap_s": MIN_GAP_S, "fill_source": FILL_SOURCE,
            "symbols": rows}


def _iso(ts_s: int | None) -> str | None:
    return None if ts_s is None else datetime.fromtimestamp(ts_s, timezone.utc).isoformat()


async def fill_all(
    *,
    stream_db: str | Path,
    fill_db: str | Path,
    symbols: list[str],
    fetch_json: FetchJson | None = None,
    max_gaps_per_symbol: int | None = None,
) -> list[dict[str, Any]]:
    store = GapFillStore(fill_db)
    if fetch_json is not None:
        return [await fill_symbol(fetch_json, stream_db=stream_db, store=store, symbol=s,
                                  max_gaps=max_gaps_per_symbol) for s in symbols]

    from sigforge.layer1_data.http_client import market_data_http_client

    async with market_data_http_client(timeout=20.0) as client:
        async def _fetch(path: str, params: dict) -> list[dict]:
            resp = await client.get(f"{FAPI}{path}", params=params)
            resp.raise_for_status()
            await asyncio.sleep(PAUSE_S)
            data = resp.json()
            if not isinstance(data, list):
                raise RuntimeError(f"unexpected aggTrades response: {str(data)[:200]}")
            return data

        results = []
        for symbol in symbols:
            try:
                results.append(await fill_symbol(_fetch, stream_db=stream_db, store=store, symbol=symbol,
                                                 max_gaps=max_gaps_per_symbol))
            except Exception as exc:  # noqa: BLE001 - one symbol failing must not stop the rest
                results.append({"symbol": symbol, "error": f"{type(exc).__name__}: {exc}"})
        return results
