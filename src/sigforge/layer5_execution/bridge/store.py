from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer5_execution.bridge.schema import IntentStatus
from sigforge.layer5_execution.bridge.whitelist import symbol_to_ft_pair

_SCHEMA = """
CREATE TABLE IF NOT EXISTS signal_intents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    pair TEXT NOT NULL,
    intent_type TEXT NOT NULL,
    side TEXT NOT NULL,
    size_pct_equity REAL NOT NULL,
    stop_loss_pct REAL,
    take_profit_pct REAL,
    confidence REAL NOT NULL,
    regime TEXT NOT NULL,
    expected_edge_bps REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    engine_target TEXT NOT NULL,
    created_at TEXT NOT NULL,
    consumed_at TEXT,
    metadata TEXT
);
CREATE INDEX IF NOT EXISTS idx_intent_status ON signal_intents(status);
CREATE INDEX IF NOT EXISTS idx_intent_engine ON signal_intents(engine_target, status);

CREATE TABLE IF NOT EXISTS fill_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_intent_id INTEGER NOT NULL,
    trace_id TEXT NOT NULL,
    engine TEXT NOT NULL,
    fill_price REAL NOT NULL,
    amount REAL NOT NULL,
    fee_usdt REAL NOT NULL,
    slippage_bps REAL NOT NULL,
    success INTEGER NOT NULL,
    raw TEXT,
    filled_at TEXT NOT NULL,
    ingested_at TEXT,
    FOREIGN KEY (signal_intent_id) REFERENCES signal_intents(id)
);
CREATE INDEX IF NOT EXISTS idx_fill_trace ON fill_events(trace_id);
CREATE INDEX IF NOT EXISTS idx_fill_ingested ON fill_events(ingested_at);
"""


class SignalBridge:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        out = dict(row)
        if "metadata" in out and out["metadata"] is not None:
            out["metadata"] = json.loads(out["metadata"])
        if "raw" in out and out["raw"] is not None:
            out["raw"] = json.loads(out["raw"])
        if "success" in out and out["success"] is not None:
            out["success"] = bool(out["success"])
        return out

    def insert_intent(
        self,
        *,
        trace_id: str,
        symbol: str,
        intent_type: str,
        side: str,
        size_pct_equity: float,
        confidence: float,
        regime: str,
        expected_edge_bps: float,
        engine_target: str,
        metadata: dict | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        market_type: str = "swap",
        status: str | None = None,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        pair = symbol_to_ft_pair(symbol, market_type=market_type)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO signal_intents (
                    trace_id, symbol, pair, intent_type, side,
                    size_pct_equity, stop_loss_pct, take_profit_pct,
                    confidence, regime, expected_edge_bps,
                    status, engine_target, created_at, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    symbol,
                    pair,
                    intent_type,
                    side,
                    size_pct_equity,
                    stop_loss_pct,
                    take_profit_pct,
                    confidence,
                    regime,
                    expected_edge_bps,
                    status or IntentStatus.PENDING,
                    engine_target,
                    now,
                    json.dumps(metadata or {}, ensure_ascii=False),
                ),
            )
            return int(cur.lastrowid)

    def list_pending(self, *, engine_target: str | None = None) -> list[dict]:
        with self._connect() as conn:
            if engine_target is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM signal_intents
                    WHERE status = ? AND engine_target = ?
                    ORDER BY id
                    """,
                    (IntentStatus.PENDING, engine_target),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM signal_intents
                    WHERE status = ?
                    ORDER BY id
                    """,
                    (IntentStatus.PENDING,),
                ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def consume(self, intent_id: int) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE signal_intents
                SET status = ?, consumed_at = ?
                WHERE id = ? AND status = ?
                """,
                (IntentStatus.CONSUMED, now, intent_id, IntentStatus.PENDING),
            )
            return cur.rowcount > 0

    def expire_stale(self, max_age_sec: int) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=max_age_sec)).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE signal_intents
                SET status = ?
                WHERE status = ? AND created_at < ?
                """,
                (IntentStatus.EXPIRED, IntentStatus.PENDING, cutoff),
            )
            return cur.rowcount

    def insert_fill(
        self,
        *,
        signal_intent_id: int,
        trace_id: str,
        engine: str,
        fill_price: float,
        amount: float,
        fee_usdt: float,
        slippage_bps: float,
        success: bool,
        raw: dict | None = None,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO fill_events (
                    signal_intent_id, trace_id, engine,
                    fill_price, amount, fee_usdt, slippage_bps,
                    success, raw, filled_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal_intent_id,
                    trace_id,
                    engine,
                    fill_price,
                    amount,
                    fee_usdt,
                    slippage_bps,
                    int(success),
                    json.dumps(raw or {}, ensure_ascii=False),
                    now,
                ),
            )
            return int(cur.lastrowid)

    def list_fills(self, *, trace_id: str | None = None, uningested: bool = False) -> list[dict]:
        clauses: list[str] = []
        params: list[object] = []

        if trace_id is not None:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if uningested:
            clauses.append("ingested_at IS NULL")

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM fill_events {where} ORDER BY id"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_intent(self, intent_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM signal_intents WHERE id = ?",
                (intent_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_dict(row)

    def mark_fill_ingested(self, fill_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE fill_events SET ingested_at = ? WHERE id = ?",
                (now, fill_id),
            )
