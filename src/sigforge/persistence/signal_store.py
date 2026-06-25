from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    regime TEXT,
    bias TEXT NOT NULL,
    confidence REAL NOT NULL,
    price_at_signal REAL NOT NULL,
    agent_votes TEXT,
    created_at TEXT NOT NULL,
    horizon_bars INTEGER DEFAULT 6,
    outcome_checked INTEGER DEFAULT 0,
    outcome_correct INTEGER,
    price_after REAL,
    return_pct REAL,
    checked_at TEXT
);

CREATE TABLE IF NOT EXISTS agent_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id INTEGER NOT NULL,
    agent_id TEXT NOT NULL,
    bias TEXT NOT NULL,
    confidence REAL NOT NULL,
    correct INTEGER,
    FOREIGN KEY(signal_id) REFERENCES analysis_signals(id)
);
"""


@dataclass
class StoredSignal:
    id: int
    trace_id: str
    symbol: str
    regime: str
    bias: str
    confidence: float
    price_at_signal: float
    created_at: str
    outcome_checked: bool
    outcome_correct: bool | None
    return_pct: float | None


class SignalStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self._path = self.db_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    def record(
        self,
        *,
        trace_id: str,
        symbol: str,
        regime: str,
        bias: str,
        confidence: float,
        price_at_signal: float,
        agent_votes: dict[str, dict],
        horizon_bars: int = 6,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cur = conn.execute(
                """
                INSERT OR REPLACE INTO analysis_signals
                (trace_id, symbol, regime, bias, confidence, price_at_signal,
                 agent_votes, created_at, horizon_bars, outcome_checked)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    trace_id,
                    symbol,
                    regime,
                    bias,
                    confidence,
                    price_at_signal,
                    json.dumps(agent_votes, ensure_ascii=False),
                    now,
                    horizon_bars,
                ),
            )
            signal_id = cur.lastrowid or 0
            conn.execute("DELETE FROM agent_outcomes WHERE signal_id = ?", (signal_id,))
            for agent_id, vote in agent_votes.items():
                conn.execute(
                    """
                    INSERT INTO agent_outcomes (signal_id, agent_id, bias, confidence, correct)
                    VALUES (?, ?, ?, ?, NULL)
                    """,
                    (signal_id, agent_id, vote.get("bias", "neutral"), vote.get("confidence", 0.5)),
                )
            conn.commit()
            return int(signal_id)

    def list_pending_outcomes(self, limit: int = 50) -> list[StoredSignal]:
        with sqlite3.connect(self._path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT id, trace_id, symbol, regime, bias, confidence, price_at_signal,
                       created_at, outcome_checked, outcome_correct, return_pct
                FROM analysis_signals
                WHERE outcome_checked = 0
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            StoredSignal(
                id=r["id"],
                trace_id=r["trace_id"],
                symbol=r["symbol"],
                regime=r["regime"] or "",
                bias=r["bias"],
                confidence=r["confidence"],
                price_at_signal=r["price_at_signal"],
                created_at=r["created_at"],
                outcome_checked=bool(r["outcome_checked"]),
                outcome_correct=bool(r["outcome_correct"]) if r["outcome_correct"] is not None else None,
                return_pct=r["return_pct"],
            )
            for r in rows
        ]

    def mark_outcome(
        self,
        signal_id: int,
        *,
        price_after: float,
        return_pct: float,
        correct: bool,
        agent_correct: dict[str, bool] | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                UPDATE analysis_signals
                SET outcome_checked = 1, outcome_correct = ?, price_after = ?,
                    return_pct = ?, checked_at = ?
                WHERE id = ?
                """,
                (int(correct), price_after, return_pct, now, signal_id),
            )
            if agent_correct:
                for agent_id, ok in agent_correct.items():
                    conn.execute(
                        "UPDATE agent_outcomes SET correct = ? WHERE signal_id = ? AND agent_id = ?",
                        (int(ok), signal_id, agent_id),
                    )
            conn.commit()

    def get_agent_votes(self, signal_id: int) -> dict:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT agent_votes FROM analysis_signals WHERE id = ?",
                (signal_id,),
            ).fetchone()
        if not row or not row[0]:
            return {}
        return json.loads(row[0])

    def accuracy_summary(self) -> dict:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN outcome_correct = 1 THEN 1 ELSE 0 END) AS correct
                FROM analysis_signals WHERE outcome_checked = 1
                """
            ).fetchone()
            total, correct = row[0], row[1] or 0
        return {
            "total_evaluated": total,
            "correct": correct,
            "accuracy": (correct / total) if total else 0.0,
        }

    def symbol_accuracy_summary(self, symbol: str) -> dict:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN outcome_correct = 1 THEN 1 ELSE 0 END) AS correct
                FROM analysis_signals
                WHERE outcome_checked = 1 AND symbol = ?
                """,
                (symbol,),
            ).fetchone()
            total, correct = row[0], row[1] or 0
        return {
            "symbol": symbol,
            "total_evaluated": total,
            "correct": correct,
            "accuracy": (correct / total) if total else 0.0,
        }

    def evaluated_in_window(
        self,
        *,
        symbol: str,
        regime: str | None = None,
        since_iso: str,
        limit: int = 500,
    ) -> list[StoredSignal]:
        query = """
            SELECT id, trace_id, symbol, regime, bias, confidence, price_at_signal,
                   created_at, outcome_checked, outcome_correct, return_pct
            FROM analysis_signals
            WHERE outcome_checked = 1 AND symbol = ? AND created_at >= ?
        """
        params: list = [symbol, since_iso]
        if regime:
            query += " AND regime = ?"
            params.append(regime)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(self._path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
        return [
            StoredSignal(
                id=r["id"],
                trace_id=r["trace_id"],
                symbol=r["symbol"],
                regime=r["regime"] or "",
                bias=r["bias"],
                confidence=r["confidence"],
                price_at_signal=r["price_at_signal"],
                created_at=r["created_at"],
                outcome_checked=True,
                outcome_correct=bool(r["outcome_correct"]) if r["outcome_correct"] is not None else None,
                return_pct=r["return_pct"],
            )
            for r in rows
        ]
