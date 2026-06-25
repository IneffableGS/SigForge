from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.execution import PendingApproval
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.position import Position

_SCHEMA = """
CREATE TABLE IF NOT EXISTS positions (
    position_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    size TEXT NOT NULL,
    entry_price TEXT NOT NULL,
    stop_loss_order_id TEXT,
    take_profit_order_ids TEXT,
    stop_loss_price TEXT,
    take_profit_price TEXT,
    trailing_pct TEXT,
    trailing_anchor TEXT,
    signal_id TEXT NOT NULL,
    status TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    leverage INTEGER NOT NULL DEFAULT 1,
    liquidation_price TEXT
);
CREATE TABLE IF NOT EXISTS pending_approvals (
    approval_id TEXT PRIMARY KEY,
    intent_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS execution_fills (
    fill_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    amount TEXT NOT NULL,
    price TEXT NOT NULL,
    intent_type TEXT NOT NULL,
    trace_id TEXT,
    realized_pnl TEXT,
    filled_at TEXT NOT NULL
);
"""


class Repository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def save_position(self, position: Position) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO positions (
                    position_id, symbol, side, size, entry_price,
                    stop_loss_order_id, take_profit_order_ids,
                    stop_loss_price, take_profit_price, trailing_pct,
                    trailing_anchor, signal_id, status, opened_at, closed_at,
                    leverage, liquidation_price
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    position.position_id,
                    position.symbol,
                    position.side,
                    str(position.size),
                    str(position.entry_price),
                    position.stop_loss_order_id,
                    json.dumps(position.take_profit_order_ids),
                    str(position.stop_loss_price) if position.stop_loss_price else None,
                    str(position.take_profit_price) if position.take_profit_price else None,
                    str(position.trailing_pct) if position.trailing_pct else None,
                    str(position.trailing_anchor) if position.trailing_anchor else None,
                    position.signal_id,
                    position.status,
                    position.opened_at.isoformat(),
                    position.closed_at.isoformat() if position.closed_at else None,
                    position.leverage,
                    str(position.liquidation_price) if position.liquidation_price else None,
                ),
            )

    def get_position(self, position_id: str) -> Position | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM positions WHERE position_id = ?", (position_id,)
            ).fetchone()
        return self._row_to_position(row) if row else None

    def list_open_positions(self) -> list[Position]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM positions WHERE status = 'open' ORDER BY opened_at ASC"
            ).fetchall()
        return [self._row_to_position(row) for row in rows]

    def count_open_positions(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM positions WHERE status = 'open'"
            ).fetchone()
        return int(row["c"])

    def get_open_position_for_symbol(self, symbol: str) -> Position | None:
        for position in self.list_open_positions():
            if position.symbol == symbol:
                return position
        return None

    def update_position_size(self, position_id: str, size: Decimal) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE positions SET size = ? WHERE position_id = ?",
                (str(size), position_id),
            )

    def close_position(self, position_id: str, closed_at: datetime | None = None) -> None:
        closed = closed_at or datetime.now(timezone.utc)
        with self._connect() as conn:
            conn.execute(
                "UPDATE positions SET status = 'closed', closed_at = ? WHERE position_id = ?",
                (closed.isoformat(), position_id),
            )

    def save_pending(self, approval: PendingApproval) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO pending_approvals (approval_id, intent_json, status, created_at) "
                "VALUES (?,?,?,?)",
                (
                    approval.approval_id,
                    approval.intent.model_dump_json(),
                    approval.status,
                    approval.created_at.isoformat(),
                ),
            )

    def get_pending(self, approval_id: str) -> PendingApproval | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pending_approvals WHERE approval_id = ?", (approval_id,)
            ).fetchone()
        return self._row_to_pending(row) if row else None

    def list_pending(self) -> list[PendingApproval]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM pending_approvals").fetchall()
        return [self._row_to_pending(row) for row in rows]

    def set_state(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_state (key, value) VALUES (?, ?)", (key, value)
            )

    def get_state(self, key: str, default: str = "0") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_state WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row else default

    def record_fill(
        self,
        *,
        fill_id: str,
        symbol: str,
        side: str,
        amount: Decimal,
        price: Decimal,
        intent_type: str,
        trace_id: str | None = None,
        realized_pnl: Decimal | None = None,
        filled_at: datetime | None = None,
    ) -> None:
        ts = (filled_at or datetime.now(timezone.utc)).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO execution_fills
                (fill_id, symbol, side, amount, price, intent_type, trace_id, realized_pnl, filled_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    fill_id,
                    symbol,
                    side,
                    str(amount),
                    str(price),
                    intent_type,
                    trace_id,
                    str(realized_pnl) if realized_pnl is not None else None,
                    ts,
                ),
            )

    def list_fills(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_fills ORDER BY filled_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def pnl_summary(self) -> dict:
        with self._connect() as conn:
            open_count = conn.execute(
                "SELECT COUNT(*) AS c FROM positions WHERE status = 'open'"
            ).fetchone()["c"]
            closed_count = conn.execute(
                "SELECT COUNT(*) AS c FROM positions WHERE status = 'closed'"
            ).fetchone()["c"]
            fill_count = conn.execute("SELECT COUNT(*) AS c FROM execution_fills").fetchone()["c"]
            pnl_rows = conn.execute(
                "SELECT realized_pnl FROM execution_fills WHERE realized_pnl IS NOT NULL"
            ).fetchall()
        realized = sum(Decimal(r["realized_pnl"]) for r in pnl_rows if r["realized_pnl"])
        return {
            "open_positions": open_count,
            "closed_positions": closed_count,
            "total_fills": fill_count,
            "realized_pnl_usdt": str(realized),
            "recent_fills": self.list_fills(10),
        }

    def _row_to_position(self, row: sqlite3.Row) -> Position:
        return Position(
            position_id=row["position_id"],
            symbol=row["symbol"],
            side=row["side"],
            size=Decimal(row["size"]),
            entry_price=Decimal(row["entry_price"]),
            stop_loss_order_id=row["stop_loss_order_id"],
            take_profit_order_ids=json.loads(row["take_profit_order_ids"] or "[]"),
            stop_loss_price=Decimal(row["stop_loss_price"]) if row["stop_loss_price"] else None,
            take_profit_price=Decimal(row["take_profit_price"]) if row["take_profit_price"] else None,
            trailing_pct=Decimal(row["trailing_pct"]) if row["trailing_pct"] else None,
            trailing_anchor=Decimal(row["trailing_anchor"]) if row["trailing_anchor"] else None,
            signal_id=row["signal_id"],
            status=row["status"],
            opened_at=datetime.fromisoformat(row["opened_at"]),
            closed_at=datetime.fromisoformat(row["closed_at"]) if row["closed_at"] else None,
            leverage=int(row["leverage"]),
            liquidation_price=Decimal(row["liquidation_price"]) if row["liquidation_price"] else None,
        )

    def _row_to_pending(self, row: sqlite3.Row) -> PendingApproval:
        return PendingApproval(
            approval_id=row["approval_id"],
            intent=TradeIntent.model_validate_json(row["intent_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            status=row["status"],
        )
