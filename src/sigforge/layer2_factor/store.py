from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS factor_values (
    ts TEXT NOT NULL,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    factor_id TEXT NOT NULL,
    value REAL,
    tier TEXT NOT NULL DEFAULT 'fast',
    PRIMARY KEY (ts, exchange, symbol, factor_id)
);

CREATE TABLE IF NOT EXISTS forward_returns (
    ts TEXT NOT NULL,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    horizon TEXT NOT NULL,
    return_pct REAL,
    PRIMARY KEY (ts, exchange, symbol, horizon)
);

CREATE TABLE IF NOT EXISTS factor_ic (
    computed_at TEXT NOT NULL,
    factor_id TEXT NOT NULL,
    horizon TEXT NOT NULL,
    window_days INTEGER NOT NULL,
    ic_mean REAL,
    ic_ir REAL,
    hit_rate REAL,
    sample_n INTEGER,
    PRIMARY KEY (computed_at, factor_id, horizon, window_days)
);

CREATE INDEX IF NOT EXISTS idx_factor_values_ts ON factor_values(ts);
CREATE INDEX IF NOT EXISTS idx_forward_returns_ts ON forward_returns(ts);
"""


class FactorPanelStore:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    @property
    def path(self) -> Path:
        return self._path

    def upsert_factors(
        self,
        *,
        ts: str,
        exchange: str,
        symbol: str,
        factors: dict[str, float],
        tier: str = "fast",
    ) -> None:
        if not factors:
            return
        rows = [
            (ts, exchange, symbol, factor_id, float(value), tier)
            for factor_id, value in factors.items()
            if value is not None
        ]
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                """
                INSERT INTO factor_values (ts, exchange, symbol, factor_id, value, tier)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(ts, exchange, symbol, factor_id)
                DO UPDATE SET value=excluded.value, tier=excluded.tier
                """,
                rows,
            )

    def upsert_many(
        self,
        *,
        factor_rows: list[tuple[str, str, str, str, float, str]],
        forward_rows: list[tuple[str, str, str, str, float]],
    ) -> None:
        """Bulk form of upsert_factors / upsert_forward_returns in one transaction.

        factor_rows: (ts, exchange, symbol, factor_id, value, tier);
        forward_rows: (ts, exchange, symbol, horizon, return_pct). Same conflict
        semantics as the single-row methods.
        """
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                """
                INSERT INTO factor_values (ts, exchange, symbol, factor_id, value, tier)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(ts, exchange, symbol, factor_id)
                DO UPDATE SET value=excluded.value, tier=excluded.tier
                """,
                factor_rows,
            )
            conn.executemany(
                """
                INSERT INTO forward_returns (ts, exchange, symbol, horizon, return_pct)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ts, exchange, symbol, horizon)
                DO UPDATE SET return_pct=excluded.return_pct
                """,
                forward_rows,
            )

    def upsert_forward_returns(
        self,
        *,
        ts: str,
        exchange: str,
        symbol: str,
        returns: dict[str, float],
    ) -> None:
        if not returns:
            return
        rows = [(ts, exchange, symbol, horizon, float(ret)) for horizon, ret in returns.items()]
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                """
                INSERT INTO forward_returns (ts, exchange, symbol, horizon, return_pct)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ts, exchange, symbol, horizon)
                DO UPDATE SET return_pct=excluded.return_pct
                """,
                rows,
            )

    def list_timestamps(self, *, exchange: str, limit: int = 100, ascending: bool = False) -> list[str]:
        order = "ASC" if ascending else "DESC"
        with sqlite3.connect(self._path) as conn:
            cur = conn.execute(
                f"""
                SELECT DISTINCT ts FROM factor_values
                WHERE exchange = ?
                ORDER BY ts {order}
                LIMIT ?
                """,
                (exchange, limit),
            )
            return [row[0] for row in cur.fetchall()]

    def list_recent_timestamps(self, *, exchange: str, limit: int) -> list[str]:
        """The latest ``limit`` panel timestamps, oldest first (a trailing window)."""
        return list(reversed(self.list_timestamps(exchange=exchange, limit=limit)))

    def load_latest_panel(self, *, exchange: str) -> tuple[str | None, dict[str, dict[str, float]]]:
        timestamps = self.list_timestamps(exchange=exchange, limit=1)
        if not timestamps:
            return None, {}
        ts = timestamps[0]
        return ts, self.load_panel(ts=ts, exchange=exchange)

    def load_panel(
        self,
        *,
        ts: str,
        exchange: str,
    ) -> dict[str, dict[str, float]]:
        with sqlite3.connect(self._path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                """
                SELECT symbol, factor_id, value FROM factor_values
                WHERE ts = ? AND exchange = ?
                """,
                (ts, exchange),
            )
            panel: dict[str, dict[str, float]] = {}
            for row in cur.fetchall():
                panel.setdefault(row["symbol"], {})[row["factor_id"]] = float(row["value"])
            return panel

    def load_forward_returns(
        self,
        *,
        ts: str,
        exchange: str,
        horizon: str,
    ) -> dict[str, float]:
        with sqlite3.connect(self._path) as conn:
            cur = conn.execute(
                """
                SELECT symbol, return_pct FROM forward_returns
                WHERE ts = ? AND exchange = ? AND horizon = ?
                """,
                (ts, exchange, horizon),
            )
            return {row[0]: float(row[1]) for row in cur if row[1] is not None}

    def save_ic(
        self,
        *,
        factor_id: str,
        horizon: str,
        window_days: int,
        ic_mean: float | None,
        ic_ir: float | None,
        hit_rate: float | None,
        sample_n: int,
    ) -> str:
        computed_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                INSERT INTO factor_ic
                (computed_at, factor_id, horizon, window_days, ic_mean, ic_ir, hit_rate, sample_n)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(computed_at, factor_id, horizon, window_days)
                DO UPDATE SET ic_mean=excluded.ic_mean, ic_ir=excluded.ic_ir,
                              hit_rate=excluded.hit_rate, sample_n=excluded.sample_n
                """,
                (computed_at, factor_id, horizon, window_days, ic_mean, ic_ir, hit_rate, sample_n),
            )
        return computed_at

    def latest_ic(
        self,
        *,
        factor_id: str | None = None,
        horizon: str | None = None,
    ) -> list[dict[str, object]]:
        clauses: list[str] = []
        params: list[object] = []
        if factor_id:
            clauses.append("factor_id = ?")
            params.append(factor_id)
        if horizon:
            clauses.append("horizon = ?")
            params.append(horizon)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with sqlite3.connect(self._path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                f"""
                SELECT * FROM factor_ic {where}
                ORDER BY computed_at DESC
                LIMIT 50
                """,
                params,
            )
            return [dict(row) for row in cur.fetchall()]
