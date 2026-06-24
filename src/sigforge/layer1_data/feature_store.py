from __future__ import annotations

import json
import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS derivative_series (
    symbol TEXT NOT NULL,
    series_type TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    value REAL NOT NULL,
    PRIMARY KEY (symbol, series_type, timestamp_ms)
);
CREATE INDEX IF NOT EXISTS idx_derivative_symbol_type
    ON derivative_series(symbol, series_type);
"""


class FeatureStore:
    """Persistent store for aligned derivative time series (funding / OI)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    def get_series(self, symbol: str, series_type: str) -> list[tuple[int, float]]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT timestamp_ms, value
                FROM derivative_series
                WHERE symbol = ? AND series_type = ?
                ORDER BY timestamp_ms
                """,
                (symbol, series_type),
            ).fetchall()
        return [(int(ts), float(val)) for ts, val in rows]

    def put_series(self, symbol: str, series_type: str, series: list[tuple[int, float]]) -> int:
        if not series:
            return 0
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO derivative_series (symbol, series_type, timestamp_ms, value)
                VALUES (?, ?, ?, ?)
                """,
                [(symbol, series_type, int(ts), float(val)) for ts, val in series],
            )
        return len(series)

    def has_series(self, symbol: str, series_type: str) -> bool:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM derivative_series
                WHERE symbol = ? AND series_type = ?
                LIMIT 1
                """,
                (symbol, series_type),
            ).fetchone()
        return row is not None

    def stats(self) -> dict[str, int]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT series_type, COUNT(*)
                FROM derivative_series
                GROUP BY series_type
                """
            ).fetchall()
        return {str(kind): int(count) for kind, count in rows}

    def dump_meta(self) -> str:
        return json.dumps({"path": str(self._path), "stats": self.stats()})
