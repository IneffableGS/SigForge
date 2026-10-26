from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecast_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    trend TEXT NOT NULL,
    forecast_return REAL NOT NULL,
    direction_prob REAL,
    confidence REAL NOT NULL,
    price_at_forecast REAL NOT NULL,
    models_used TEXT,
    created_at TEXT NOT NULL,
    outcome_checked INTEGER DEFAULT 0,
    direction_correct INTEGER,
    price_after REAL,
    actual_return_pct REAL,
    mae_pct REAL,
    checked_at TEXT
);
CREATE TABLE IF NOT EXISTS model_performance (
    model_id TEXT PRIMARY KEY,
    evaluated INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0
);
"""


@dataclass
class StoredForecast:
    id: int
    trace_id: str
    symbol: str
    trend: str
    forecast_return: float
    price_at_forecast: float
    outcome_checked: bool
    created_at: str | None = None
    horizon: int | None = None
    # None for records written before 2026-10-26: their horizon (bars) cannot
    # be turned into a maturity time, so they are never scored (HG-FIX-1026E, D5).
    timeframe: str | None = None


class ForecastStore:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(forecast_records)")}
            if "timeframe" not in cols:
                conn.execute("ALTER TABLE forecast_records ADD COLUMN timeframe TEXT")

    def record_count(self) -> int:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute("SELECT COUNT(*) FROM forecast_records").fetchone()
        return int(row[0]) if row else 0

    def record(
        self,
        *,
        trace_id: str,
        symbol: str,
        horizon: int,
        trend: str,
        forecast_return: float,
        confidence: float,
        price_at_forecast: float,
        direction_prob: float | None = None,
        models_used: dict | None = None,
        timeframe: str | None = None,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cur = conn.execute(
                """
                INSERT OR REPLACE INTO forecast_records
                (trace_id, symbol, horizon, trend, forecast_return, direction_prob,
                 confidence, price_at_forecast, models_used, created_at, timeframe)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    symbol,
                    horizon,
                    trend,
                    forecast_return,
                    direction_prob,
                    confidence,
                    price_at_forecast,
                    json.dumps(models_used or {}),
                    now,
                    timeframe,
                ),
            )
            return int(cur.lastrowid)

    def pending(self, limit: int = 100) -> list[StoredForecast]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT id, trace_id, symbol, trend, forecast_return, price_at_forecast, outcome_checked,
                       created_at, horizon, timeframe
                FROM forecast_records
                WHERE outcome_checked = 0
                ORDER BY id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            StoredForecast(
                id=r[0],
                trace_id=r[1],
                symbol=r[2],
                trend=r[3],
                forecast_return=r[4],
                price_at_forecast=r[5],
                outcome_checked=bool(r[6]),
                created_at=r[7],
                horizon=r[8],
                timeframe=r[9],
            )
            for r in rows
        ]

    def mark_outcome(
        self,
        record_id: int,
        *,
        price_after: float,
        direction_correct: bool,
        actual_return_pct: float,
        mae_pct: float,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT models_used FROM forecast_records WHERE id = ?",
                (record_id,),
            ).fetchone()
            conn.execute(
                """
                UPDATE forecast_records
                SET outcome_checked = 1,
                    direction_correct = ?,
                    price_after = ?,
                    actual_return_pct = ?,
                    mae_pct = ?,
                    checked_at = ?
                WHERE id = ?
                """,
                (int(direction_correct), price_after, actual_return_pct, mae_pct, now, record_id),
            )
            if row and row[0]:
                try:
                    models_used = json.loads(row[0])
                except json.JSONDecodeError:
                    models_used = {}
                for model_id, status in models_used.items():
                    if status != "ok":
                        continue
                    conn.execute(
                        """
                        INSERT INTO model_performance (model_id, evaluated, correct)
                        VALUES (?, 1, ?)
                        ON CONFLICT(model_id) DO UPDATE SET
                            evaluated = evaluated + 1,
                            correct = correct + excluded.correct
                        """,
                        (model_id, int(direction_correct)),
                    )

    def model_weights(self, *, floor: float = 0.15, default: float = 1.0) -> dict[str, float]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                "SELECT model_id, evaluated, correct FROM model_performance WHERE evaluated > 0"
            ).fetchall()
        if not rows:
            return {}
        weights: dict[str, float] = {}
        for model_id, evaluated, correct in rows:
            accuracy = (correct or 0) / evaluated if evaluated else 0.5
            weights[model_id] = max(floor, default * (0.5 + accuracy))
        return weights

    def accuracy_summary(self) -> dict:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN outcome_checked = 1 THEN 1 ELSE 0 END) AS evaluated,
                    SUM(CASE WHEN direction_correct = 1 THEN 1 ELSE 0 END) AS correct
                FROM forecast_records
                """
            ).fetchone()
        total, evaluated, correct = row or (0, 0, 0)
        evaluated = evaluated or 0
        correct = correct or 0
        return {
            "total_recorded": total,
            "total_evaluated": evaluated,
            "direction_accuracy": (correct / evaluated) if evaluated else None,
        }
