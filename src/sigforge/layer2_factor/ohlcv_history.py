"""EP1 Phase 10 I2: raw OHLCV history storage contract (ohlcv_history).

Stores raw Binance 4h OHLCV bars with full provenance (exchange / market_type /
universe_version / source). Idempotent upsert (REPLAY-1) and a stable read-only
window query used by I3 (I3 never talks to ccxt directly).

Bar timestamp semantics: ts = bar START time (ALIGN-1); BAR-1 (no unfinished
bars) is enforced at backfill time, not here.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ohlcv_history (
    ts TEXT NOT NULL,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    source TEXT NOT NULL,
    market_type TEXT NOT NULL,
    universe_version TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (ts, exchange, symbol, timeframe)
);
CREATE INDEX IF NOT EXISTS idx_ohlcv_lookup
    ON ohlcv_history(exchange, symbol, timeframe, ts);
"""


class OhlcvHistoryStore:
    """Raw OHLCV history (I2 output / I3 input contract)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    @property
    def path(self) -> str:
        return self._path

    def upsert_bars(self, rows: list[dict]) -> int:
        """Idempotent insert-or-replace (REPLAY-1): same key never duplicates."""
        if not rows:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cur = conn.executemany(
                """
                INSERT OR REPLACE INTO ohlcv_history
                (ts, exchange, symbol, timeframe, open, high, low, close, volume,
                 source, market_type, universe_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        str(r["ts"]), str(r["exchange"]), str(r["symbol"]),
                        str(r["timeframe"]), float(r["open"]), float(r["high"]),
                        float(r["low"]), float(r["close"]), float(r["volume"]),
                        str(r.get("source", "binance_ccxt")),
                        str(r.get("market_type", "")),
                        r.get("universe_version"),
                        now,
                    )
                    for r in rows
                ],
            )
            return cur.rowcount

    def load_window(
        self,
        *,
        exchange: str,
        symbol: str,
        timeframe: str,
        start_ts: str,
        end_ts: str,
    ) -> list[dict]:
        """Stable read-only window query (I3 consumption contract)."""
        with sqlite3.connect(self._path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT ts, exchange, symbol, timeframe, open, high, low, close,
                       volume, source, market_type, universe_version
                FROM ohlcv_history
                WHERE exchange = ? AND symbol = ? AND timeframe = ?
                  AND ts >= ? AND ts <= ?
                ORDER BY ts ASC
                """,
                (exchange, symbol, timeframe, start_ts, end_ts),
            ).fetchall()
            return [dict(r) for r in rows]

    def count(self, *, exchange: str | None = None, symbol: str | None = None) -> int:
        q, params = "SELECT COUNT(*) FROM ohlcv_history WHERE 1=1", []
        if exchange:
            q += " AND exchange = ?"
            params.append(exchange)
        if symbol:
            q += " AND symbol = ?"
            params.append(symbol)
        with sqlite3.connect(self._path) as conn:
            return int(conn.execute(q, params).fetchone()[0])

    def duplicate_keys(self) -> int:
        """Rows sharing the same (ts, exchange, symbol, timeframe) - should be 0."""
        with sqlite3.connect(self._path) as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) - COUNT(DISTINCT ts || '|' || exchange || '|' || "
                    "symbol || '|' || timeframe) FROM ohlcv_history"
                ).fetchone()[0]
            )
