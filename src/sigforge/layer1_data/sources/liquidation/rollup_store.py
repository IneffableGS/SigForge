from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path


class LiquidationRollupStore:
    """SQLite-backed 24h rolling liquidation aggregates per Binance futures symbol."""

    def __init__(self, db_path: str | Path, *, retention_ms: int | None = 86_400_000) -> None:
        # retention_ms=None keeps every event (research stores, e.g. Bybit; OI-36).
        self._retention_ms = retention_ms
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS liquidation_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    notional_usd REAL NOT NULL,
                    event_ts_ms INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_liq_symbol_ts ON liquidation_events(symbol, event_ts_ms)"
            )
            # coverage_24h scans by time across symbols; needed once history is kept (OI-38)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_liq_ts ON liquidation_events(event_ts_ms)")
            conn.commit()

    def record_event(
        self,
        *,
        symbol: str,
        side: str,
        notional_usd: float,
        event_ts_ms: int,
    ) -> None:
        if notional_usd <= 0:
            return
        with self._lock:
            with sqlite3.connect(self._path) as conn:
                conn.execute(
                    """
                    INSERT INTO liquidation_events(symbol, side, notional_usd, event_ts_ms)
                    VALUES (?, ?, ?, ?)
                    """,
                    (symbol.upper(), side.upper(), float(notional_usd), int(event_ts_ms)),
                )
                if self._retention_ms is not None:
                    cutoff = int(time.time() * 1000) - self._retention_ms
                    conn.execute(
                        "DELETE FROM liquidation_events WHERE event_ts_ms < ?",
                        (cutoff,),
                    )
                conn.commit()

    def rollup_24h(self, trading_symbol: str) -> dict[str, float | int | None]:
        from sigforge.layer1_data.sources.symbols import binance_futures_symbol

        symbol = binance_futures_symbol(trading_symbol)
        cutoff = int(time.time() * 1000) - 86_400_000
        with self._lock:
            with sqlite3.connect(self._path) as conn:
                rows = conn.execute(
                    """
                    SELECT side, SUM(notional_usd), COUNT(*), MAX(event_ts_ms)
                    FROM liquidation_events
                    WHERE symbol = ? AND event_ts_ms >= ?
                    GROUP BY side
                    """,
                    (symbol, cutoff),
                ).fetchall()

        long_usd = 0.0
        short_usd = 0.0
        event_count = 0
        last_ts: int | None = None
        for side, total, count, max_ts in rows:
            total_f = float(total or 0)
            event_count += int(count or 0)
            if max_ts is not None:
                last_ts = max(last_ts or 0, int(max_ts))
            if side == "SELL":
                long_usd += total_f
            elif side == "BUY":
                short_usd += total_f

        if event_count == 0:
            return {
                "liquidation_long_usd": None,
                "liquidation_short_usd": None,
                "liquidation_24h_usd": None,
                "event_count": 0,
                "last_event_ts_ms": None,
            }

        return {
            "liquidation_long_usd": long_usd,
            "liquidation_short_usd": short_usd,
            "liquidation_24h_usd": long_usd + short_usd,
            "event_count": event_count,
            "last_event_ts_ms": last_ts,
        }


    def coverage_24h(self, *, max_silence_ms: int = 15 * 60_000, now_ms: int | None = None) -> float:
        """Share of the last 24 h the all-market feed was demonstrably receiving.

        The all-market stream carries events every few minutes, so a silence
        longer than ``max_silence_ms`` (from the window start, between events,
        or up to now) counts as not covered. A store filled only while a
        short-lived process was alive therefore reports a tiny coverage.
        """
        now_ms = int(time.time() * 1000) if now_ms is None else now_ms
        start = now_ms - 86_400_000
        with self._lock:
            with sqlite3.connect(self._path) as conn:
                minutes = [r[0] for r in conn.execute(
                    "SELECT DISTINCT event_ts_ms / 60000 FROM liquidation_events WHERE event_ts_ms >= ? ORDER BY 1",
                    (start,))]
        points = [start] + [m * 60_000 for m in minutes] + [now_ms]
        uncovered = sum(b - a for a, b in zip(points, points[1:]) if b - a > max_silence_ms)
        return max(0.0, 1.0 - uncovered / 86_400_000)


_shared_store: LiquidationRollupStore | None = None
_shared_store_path: str | None = None


def get_rollup_store(db_path: str) -> LiquidationRollupStore:
    global _shared_store, _shared_store_path
    if _shared_store is None or _shared_store_path != db_path:
        _shared_store = LiquidationRollupStore(db_path)
        _shared_store_path = db_path
    return _shared_store
