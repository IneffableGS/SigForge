"""Profile-isolated orderbook timeseries store (Sprint 3A Commit 2).

SQLite-backed rolling store for orderbook snapshots and diffDepth events.
The DB lives under the active profile data dir (``<data_dir>/orderbook_timeseries.db``)
so canonical repo data is never written from an isolated profile. Thread-safe
for the WS consumer task.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.orderbook.binance_ws import OrderbookDiff


class OrderbookTimeseriesStore:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    @property
    def path(self) -> Path:
        return self._path

    def _init_db(self) -> None:
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orderbook_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    ts_ms INTEGER NOT NULL,
                    best_bid REAL,
                    best_ask REAL,
                    bid_depth_notional REAL,
                    ask_depth_notional REAL,
                    spread_bps REAL,
                    imbalance REAL,
                    levels_json TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orderbook_diffs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    ts_ms INTEGER NOT NULL,
                    first_update_id INTEGER NOT NULL,
                    final_update_id INTEGER NOT NULL,
                    bids_json TEXT,
                    asks_json TEXT
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ob_snap_symbol_ts "
                "ON orderbook_snapshots(symbol, ts_ms)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ob_diff_symbol_ts "
                "ON orderbook_diffs(symbol, ts_ms)"
            )
            conn.commit()

    def record_snapshot(
        self,
        *,
        symbol: str,
        ts_ms: int,
        best_bid: float | None,
        best_ask: float | None,
        bid_depth_notional: float | None,
        ask_depth_notional: float | None,
        spread_bps: float | None,
        imbalance: float | None,
        levels: dict[str, Any] | None = None,
    ) -> None:
        with self._lock, sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                INSERT INTO orderbook_snapshots
                    (symbol, ts_ms, best_bid, best_ask, bid_depth_notional,
                     ask_depth_notional, spread_bps, imbalance, levels_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    symbol,
                    ts_ms,
                    best_bid,
                    best_ask,
                    bid_depth_notional,
                    ask_depth_notional,
                    spread_bps,
                    imbalance,
                    json.dumps(levels) if levels is not None else None,
                ),
            )
            conn.commit()

    def record_diff(self, diff: OrderbookDiff) -> None:
        with self._lock, sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                INSERT INTO orderbook_diffs
                    (symbol, ts_ms, first_update_id, final_update_id, bids_json, asks_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    diff.symbol,
                    diff.event_ts_ms,
                    diff.first_update_id,
                    diff.final_update_id,
                    json.dumps(diff.bids),
                    json.dumps(diff.asks),
                ),
            )
            conn.commit()

    async def record_diff_async(self, diff: OrderbookDiff) -> None:
        self.record_diff(diff)

    def recent_snapshots(
        self, symbol: str, *, window_sec: int, now_ms: int | None = None
    ) -> list[dict[str, Any]]:
        now_ms = now_ms if now_ms is not None else self._now_ms()
        cutoff = now_ms - window_sec * 1000
        with self._lock, sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT symbol, ts_ms, best_bid, best_ask, bid_depth_notional,
                       ask_depth_notional, spread_bps, imbalance, levels_json
                FROM orderbook_snapshots
                WHERE symbol = ? AND ts_ms >= ?
                ORDER BY ts_ms ASC
                """,
                (symbol, cutoff),
            ).fetchall()
        return [
            {
                "symbol": r[0],
                "ts_ms": r[1],
                "best_bid": r[2],
                "best_ask": r[3],
                "bid_depth_notional": r[4],
                "ask_depth_notional": r[5],
                "spread_bps": r[6],
                "imbalance": r[7],
                "levels": json.loads(r[8]) if r[8] else None,
            }
            for r in rows
        ]

    def recent_diffs(
        self, symbol: str, *, window_sec: int, now_ms: int | None = None
    ) -> list[OrderbookDiff]:
        now_ms = now_ms if now_ms is not None else self._now_ms()
        cutoff = now_ms - window_sec * 1000
        with self._lock, sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT symbol, ts_ms, first_update_id, final_update_id, bids_json, asks_json
                FROM orderbook_diffs
                WHERE symbol = ? AND ts_ms >= ?
                ORDER BY ts_ms ASC
                """,
                (symbol, cutoff),
            ).fetchall()
        return [
            OrderbookDiff(
                symbol=r[0],
                event_ts_ms=r[1],
                first_update_id=r[2],
                final_update_id=r[3],
                bids=tuple(tuple(x) for x in json.loads(r[4])),
                asks=tuple(tuple(x) for x in json.loads(r[5])),
            )
            for r in rows
        ]

    def prune(self, *, keep_sec: int = 3600, now_ms: int | None = None) -> int:
        now_ms = now_ms if now_ms is not None else self._now_ms()
        cutoff = now_ms - keep_sec * 1000
        with self._lock, sqlite3.connect(self._path) as conn:
            removed = conn.execute(
                "DELETE FROM orderbook_diffs WHERE ts_ms < ?", (cutoff,)
            ).rowcount + conn.execute(
                "DELETE FROM orderbook_snapshots WHERE ts_ms < ?", (cutoff,)
            ).rowcount
            conn.commit()
        return int(removed)

    @staticmethod
    def _now_ms() -> int:
        import time

        return int(time.time() * 1000)
