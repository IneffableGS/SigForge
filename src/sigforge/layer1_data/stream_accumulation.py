"""Per-second accumulation of Binance USDT-M bookTicker + aggTrade streams.

Raw bookTicker / aggTrade for a 20-symbol universe is several GB a day, so each
(symbol, second) is reduced to one row: the last best bid/ask of that second and
the second's aggressive buy / sell volume, trade count and trade high / low.
That keeps a month at a few GB while still supporting order-flow features and a
quote-based simulated fill (cross the spread at the recorded best price; a limit
order fills when a trade prints through it).

Only completed seconds are written, so a row never changes after it lands. The
stream health thresholds follow docs/research/2026-09-11-phase13-failure-postmortem.md:
stale after 120 s without exchange events, fatal after 600 s.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

# bookTicker lives under /public, aggTrade under /market; a wrong route connects
# but never delivers a message (verified 2026-10-24).
PUBLIC_STREAM = "wss://fstream.binance.com/public/stream?streams="
MARKET_STREAM = "wss://fstream.binance.com/market/stream?streams="
STALE_AFTER_S = 120
FATAL_AFTER_S = 600
# 2026-10-26: through the local proxy one /public connection carrying all 20
# bookTicker streams (~1300 msg/s) dropped every ~15 s ("no close frame"), while
# 4 connections of 5 symbols held for 60 s at ~2300 msg/s in total. BTC and ETH
# alone are ~700 msg/s each and their connections still drop a few times an
# hour, at different moments on independent connections, so the shards holding
# them get a second, redundant connection (the aggregator keeps the newest quote).
BOOK_SHARD_SIZE = 5
REDUNDANT_BOOK_SHARDS = 2

_COLUMNS = ("symbol", "ts_s", "bid", "bid_qty", "ask", "ask_qty",
            "buy_qty", "sell_qty", "trades", "high", "low")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stream_1s (
    symbol TEXT NOT NULL,
    ts_s INTEGER NOT NULL,
    bid REAL, bid_qty REAL, ask REAL, ask_qty REAL,
    buy_qty REAL NOT NULL, sell_qty REAL NOT NULL, trades INTEGER NOT NULL,
    high REAL, low REAL,
    PRIMARY KEY (symbol, ts_s)
);
"""


def stream_urls(symbols: list[str]) -> dict[str, str]:
    """One combined-stream URL per route: {"book": ..., "trade": ...}."""
    return {
        "book": PUBLIC_STREAM + "/".join(f"{s.lower()}@bookTicker" for s in symbols),
        "trade": MARKET_STREAM + "/".join(f"{s.lower()}@aggTrade" for s in symbols),
    }


def stream_connections(symbols: list[str], book_shard_size: int = BOOK_SHARD_SIZE,
                       redundant_book_shards: int = REDUNDANT_BOOK_SHARDS) -> dict[str, str]:
    """Connection name -> URL: bookTicker split into "book0".."bookN", one "trade".

    Symbols are dealt round-robin, so the busiest (first-listed) symbols land on
    different book connections; the first ``redundant_book_shards`` shards get a
    duplicate connection "book<i>r". Trades stay on one connection (a duplicate
    would double-count volume).
    """
    shards = max(1, -(-len(symbols) // book_shard_size))
    urls = {f"book{i}": stream_urls(symbols[i::shards])["book"] for i in range(shards)}
    for i in range(min(redundant_book_shards, shards)):
        urls[f"book{i}r"] = urls[f"book{i}"]
    urls["trade"] = stream_urls(symbols)["trade"]
    return urls


def parse_stream_message(raw: str) -> dict | None:
    """Normalized bookTicker / aggTrade event, or None for anything else."""
    try:
        data = json.loads(raw).get("data") or {}
        kind = data.get("e")
        if kind == "bookTicker":
            return {"kind": "book", "symbol": data["s"], "ms": int(data.get("T") or data["E"]),
                    "update_id": int(data.get("u") or 0),
                    "bid": float(data["b"]), "bid_qty": float(data["B"]),
                    "ask": float(data["a"]), "ask_qty": float(data["A"])}
        if kind == "aggTrade":
            # m = buyer is the maker, i.e. the aggressor sold.
            return {"kind": "trade", "symbol": data["s"], "ms": int(data["T"]),
                    "price": float(data["p"]), "qty": float(data["q"]), "aggressor_sell": bool(data["m"])}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    return None


class SecondAggregator:
    def __init__(self) -> None:
        self._rows: dict[tuple[str, int], dict] = {}
        # (event ms, update id) of the quote held per row: with redundant book
        # connections the same update can arrive twice and out of order.
        self._quote_order: dict[tuple[str, int], tuple[int, int]] = {}

    def _row(self, symbol: str, second: int) -> dict:
        key = (symbol, second)
        if key not in self._rows:
            self._rows[key] = {"symbol": symbol, "ts_s": second, "bid": None, "bid_qty": None,
                               "ask": None, "ask_qty": None, "buy_qty": 0.0, "sell_qty": 0.0,
                               "trades": 0, "high": None, "low": None}
        return self._rows[key]

    def ingest(self, event: dict | None) -> None:
        if event is None:
            return
        row = self._row(event["symbol"], event["ms"] // 1000)
        if event["kind"] == "book":
            slot = (event["symbol"], event["ms"] // 1000)
            order = (event["ms"], event.get("update_id", 0))
            if order < self._quote_order.get(slot, (-1, -1)):
                return
            self._quote_order[slot] = order
            for key in ("bid", "bid_qty", "ask", "ask_qty"):
                row[key] = event[key]
            return
        price = event["price"]
        row["sell_qty" if event["aggressor_sell"] else "buy_qty"] += event["qty"]
        row["trades"] += 1
        row["high"] = price if row["high"] is None else max(row["high"], price)
        row["low"] = price if row["low"] is None else min(row["low"], price)

    def flush(self, *, before_second: int) -> list[dict]:
        """Remove and return every row whose second is complete (< before_second)."""
        done = sorted(k for k in self._rows if k[1] < before_second)
        for k in done:
            self._quote_order.pop(k, None)
        return [self._rows.pop(k) for k in done]


class MarketStreamStore:
    def __init__(self, path: str | Path) -> None:
        self._path = str(path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    def upsert(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        values = [tuple(row[c] for c in _COLUMNS) for row in rows]
        # A second can arrive in two parts (book and trades on separate routes, or a
        # late message after a reconnect): merge instead of overwriting.
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                f"INSERT INTO stream_1s ({', '.join(_COLUMNS)}) "
                f"VALUES ({', '.join('?' for _ in _COLUMNS)}) "
                "ON CONFLICT(symbol, ts_s) DO UPDATE SET "
                "bid=COALESCE(excluded.bid, bid), bid_qty=COALESCE(excluded.bid_qty, bid_qty), "
                "ask=COALESCE(excluded.ask, ask), ask_qty=COALESCE(excluded.ask_qty, ask_qty), "
                "buy_qty=buy_qty + excluded.buy_qty, sell_qty=sell_qty + excluded.sell_qty, "
                "trades=trades + excluded.trades, "
                "high=CASE WHEN high IS NULL OR excluded.high > high THEN excluded.high ELSE high END, "
                "low=CASE WHEN low IS NULL OR excluded.low < low THEN excluded.low ELSE low END",
                values,
            )
        return len(values)

    def row(self, symbol: str, ts_s: int) -> dict | None:
        with sqlite3.connect(self._path) as conn:
            found = conn.execute(
                f"SELECT {', '.join(_COLUMNS)} FROM stream_1s WHERE symbol=? AND ts_s=?", (symbol, ts_s)
            ).fetchone()
        return dict(zip(_COLUMNS, found)) if found else None

    def load(self, symbol: str, *, start_s: int, end_s: int) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                f"SELECT {', '.join(_COLUMNS)} FROM stream_1s WHERE symbol=? AND ts_s BETWEEN ? AND ? ORDER BY ts_s",
                (symbol, start_s, end_s),
            ).fetchall()
        return [dict(zip(_COLUMNS, r)) for r in rows]

    def count(self, symbol: str) -> int:
        with sqlite3.connect(self._path) as conn:
            return conn.execute("SELECT COUNT(*) FROM stream_1s WHERE symbol=?", (symbol,)).fetchone()[0]


def stream_health(*, last_event_ms: int | None, now_ms: int, started_ms: int | None = None) -> str:
    """healthy / stale / fatal from the age of the newest exchange event."""
    reference = last_event_ms if last_event_ms is not None else started_ms
    if reference is None:
        return "fatal"
    age_s = (now_ms - reference) / 1000
    if age_s > FATAL_AFTER_S:
        return "fatal"
    if age_s > STALE_AFTER_S:
        return "stale"
    return "healthy"


_HEALTH_RANK = {"healthy": 0, "stale": 1, "fatal": 2}


def worst_health(*states: str) -> str:
    """Overall health of several connections: one dead stream must not hide behind a live one."""
    return max(states, key=_HEALTH_RANK.__getitem__)


SHUTDOWN_GRACE_S = 10.0


async def shutdown_tasks(tasks, *, grace_s: float = SHUTDOWN_GRACE_S, on_timeout) -> bool:
    """Cancel ``tasks`` and wait at most ``grace_s`` for them to finish (OI-54).

    Returns True when every task ended. Otherwise ``on_timeout`` receives the names of the
    tasks still running and False is returned: a task that swallows its cancellation
    (Python 3.11 ``asyncio.wait_for`` can) must not keep a dead collector alive forever,
    so the caller's ``on_timeout`` is expected to end the process.
    """
    import asyncio

    tasks = [t for t in tasks if t is not None]
    for task in tasks:
        task.cancel()
    if not tasks:
        return True
    _, pending = await asyncio.wait(tasks, timeout=grace_s)
    if pending:
        on_timeout(sorted(t.get_name() for t in pending))
        return False
    return True
