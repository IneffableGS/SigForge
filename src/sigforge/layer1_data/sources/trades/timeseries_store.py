"""Profile-isolated trades timeseries store (Sprint 3C Commit 2).

SQLite-backed rolling store for aggTrade ticks. DB lives under the active
profile data dir (``<data_dir>/trades_timeseries.db``) so canonical repo data
is never written from an isolated profile. CVD is computed ONLY from the
reliable ``is_buyer_maker`` direction flag.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.trades.binance_ws import TradeTick


class TradeTimeseriesStore:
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
                CREATE TABLE IF NOT EXISTS trade_ticks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    ts_ms INTEGER NOT NULL,
                    price REAL NOT NULL,
                    qty REAL NOT NULL,
                    is_buyer_maker INTEGER NOT NULL,
                    agg_trade_id INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trades_symbol_ts "
                "ON trade_ticks(symbol, ts_ms)"
            )
            conn.commit()

    def record_tick(self, tick: TradeTick) -> None:
        with self._lock, sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                INSERT INTO trade_ticks
                    (symbol, ts_ms, price, qty, is_buyer_maker, agg_trade_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    tick.symbol,
                    tick.ts_ms,
                    tick.price,
                    tick.qty,
                    1 if tick.is_buyer_maker else 0,
                    tick.agg_trade_id,
                ),
            )
            conn.commit()

    async def record_tick_async(self, tick: TradeTick) -> None:
        self.record_tick(tick)

    def recent_ticks(
        self, symbol: str, *, window_sec: int, now_ms: int | None = None
    ) -> list[TradeTick]:
        now_ms = now_ms if now_ms is not None else self._now_ms()
        cutoff = now_ms - window_sec * 1000
        with self._lock, sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT symbol, ts_ms, price, qty, is_buyer_maker, agg_trade_id
                FROM trade_ticks
                WHERE symbol = ? AND ts_ms >= ?
                ORDER BY ts_ms ASC
                """,
                (symbol, cutoff),
            ).fetchall()
        return [
            TradeTick(
                symbol=r[0],
                ts_ms=r[1],
                price=r[2],
                qty=r[3],
                is_buyer_maker=bool(r[4]),
                agg_trade_id=r[5],
            )
            for r in rows
        ]

    def cvd_series(
        self, symbol: str, *, window_sec: int, now_ms: int | None = None
    ) -> list[dict[str, float]]:
        """Rolling CVD series (buy_vol - sell_vol) from real trade direction."""
        ticks = self.recent_ticks(symbol, window_sec=window_sec, now_ms=now_ms)
        out: list[dict[str, float]] = []
        buy = 0.0
        sell = 0.0
        for tick in ticks:
            if tick.is_buyer_maker:
                sell += tick.qty
            else:
                buy += tick.qty
            out.append({"ts_ms": float(tick.ts_ms), "cvd": buy - sell})
        return out

    def prune(self, *, keep_sec: int = 3600, now_ms: int | None = None) -> int:
        now_ms = now_ms if now_ms is not None else self._now_ms()
        cutoff = now_ms - keep_sec * 1000
        with self._lock, sqlite3.connect(self._path) as conn:
            removed = conn.execute(
                "DELETE FROM trade_ticks WHERE ts_ms < ?", (cutoff,)
            ).rowcount
            conn.commit()
        return int(removed)

    @staticmethod
    def _now_ms() -> int:
        import time

        return int(time.time() * 1000)
