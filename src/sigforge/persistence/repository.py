from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sigforge.contracts.execution import PendingApproval
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.position import Position
from sigforge.persistence.sqlite import connect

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
    created_at TEXT NOT NULL,
    expires_at TEXT
);
CREATE TABLE IF NOT EXISTS approval_events (
    event_id TEXT PRIMARY KEY,
    approval_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT,
    created_at TEXT NOT NULL,
    processed_at TEXT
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
    fee_usdt TEXT,
    intent_type TEXT NOT NULL,
    trace_id TEXT,
    realized_pnl TEXT,
    filled_at TEXT NOT NULL,
    -- HG12-C-LIVE-EXECUTION-TRUTH provenance (all nullable by design).
    -- ``filled_at`` keeps its existing meaning = LOCAL PERSISTENCE time;
    -- ``venue_filled_at`` is the venue execution timestamp (never the same).
    venue_trade_id TEXT,
    venue_filled_at TEXT,
    fee_source TEXT,
    arrival_bbo_observation_id TEXT,
    arrival_bbo_received_at TEXT,
    arrival_slippage_bps TEXT
);
CREATE TABLE IF NOT EXISTS oms_orders (
    order_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    status TEXT NOT NULL,
    client_order_id TEXT,
    updated_at TEXT NOT NULL,
    internal_order_id TEXT,
    exchange_order_id TEXT
);
CREATE TABLE IF NOT EXISTS fill_corrections (
    correction_id TEXT PRIMARY KEY,
    original_fill_id TEXT NOT NULL,
    correction_type TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    source TEXT,
    evidence TEXT
);
"""

_FILL_CORRECTION_TYPES = ("VOID",)

_OMS_ORDER_NEW_COLUMNS = {
    "internal_order_id": "TEXT",
    "exchange_order_id": "TEXT",
}


class Repository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            self._migrate_oms_orders(conn)
            self._migrate_pending_approvals(conn)
            self._migrate_execution_fills(conn)

    @staticmethod
    def _migrate_execution_fills(conn: sqlite3.Connection) -> None:
        """Idempotent, additive migration of ``execution_fills``.

        fee_usdt (legacy) plus the HG12-C-LIVE-EXECUTION-TRUTH provenance
        columns. Every column is nullable and **no historical row is
        backfilled**: previously unknown provenance stays NULL (UNKNOWN is never
        rewritten as zero or as an inferred value).
        """
        cols = {row[1] for row in conn.execute("PRAGMA table_info(execution_fills)")}
        additions = (
            ("fee_usdt", "TEXT"),
            ("venue_trade_id", "TEXT"),
            ("venue_filled_at", "TEXT"),
            ("fee_source", "TEXT"),
            ("arrival_bbo_observation_id", "TEXT"),
            ("arrival_bbo_received_at", "TEXT"),
            ("arrival_slippage_bps", "TEXT"),
        )
        for name, sql_type in additions:
            if name not in cols:
                conn.execute(f"ALTER TABLE execution_fills ADD COLUMN {name} {sql_type}")
        conn.commit()

    @staticmethod
    def _migrate_pending_approvals(conn: sqlite3.Connection) -> None:
        """Idempotent migration: add expires_at + backfill from intent_json."""
        cols = {row[1] for row in conn.execute("PRAGMA table_info(pending_approvals)")}
        if "expires_at" not in cols:
            conn.execute("ALTER TABLE pending_approvals ADD COLUMN expires_at TEXT")
        # Backfill expires_at for legacy rows (from intent.valid_until).
        rows = conn.execute(
            "SELECT approval_id, intent_json FROM pending_approvals WHERE expires_at IS NULL"
        ).fetchall()
        for approval_id, intent_json in rows:
            try:
                intent = TradeIntent.model_validate_json(intent_json)
                valid_until = intent.valid_until
                if valid_until.tzinfo is None:
                    valid_until = valid_until.replace(tzinfo=timezone.utc)
                conn.execute(
                    "UPDATE pending_approvals SET expires_at = ? WHERE approval_id = ?",
                    (valid_until.isoformat(), approval_id),
                )
            except Exception:  # noqa: BLE001 - preserve row, leave NULL (app-layer guard)
                continue

    @staticmethod
    def _migrate_oms_orders(conn: sqlite3.Connection) -> None:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(oms_orders)").fetchall()}
        for name, decl in _OMS_ORDER_NEW_COLUMNS.items():
            if name not in cols:
                conn.execute(f"ALTER TABLE oms_orders ADD COLUMN {name} {decl}")
        conn.execute(
            """
            UPDATE oms_orders
            SET internal_order_id = order_id
            WHERE internal_order_id IS NULL OR internal_order_id = ''
            """
        )
        conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self.db_path, timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            conn.execute("PRAGMA journal_mode=WAL").fetchone()
        except sqlite3.OperationalError:
            pass  # read-only/immutable filesystem: fall back to default journal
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

    def save_pending(
        self,
        approval: PendingApproval,
        *,
        expires_at: str | None = None,
    ) -> None:
        # A pending approval is identity-bound for its entire lifecycle.
        # Reusing an approval_id for another intent would make validate(A) →
        # confirm(B) possible.  Status/expiry updates for the same intent stay
        # supported; identity-changing replacements fail closed.
        with self._connect() as conn:
            row = conn.execute(
                "SELECT intent_json FROM pending_approvals WHERE approval_id = ?",
                (approval.approval_id,),
            ).fetchone()
        if row is not None:
            existing = json.loads(str(row["intent_json"]))
            if existing.get("intent_id") != approval.intent.intent_id:
                raise ValueError("pending approval intent identity is immutable")
        if expires_at is None:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT expires_at FROM pending_approvals WHERE approval_id = ?",
                    (approval.approval_id,),
                ).fetchone()
            if row is not None and row["expires_at"]:
                expires_at = str(row["expires_at"])
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO pending_approvals "
                "(approval_id, intent_json, status, created_at, expires_at) "
                "VALUES (?,?,?,?,?)",
                (
                    approval.approval_id,
                    approval.intent.model_dump_json(),
                    approval.status,
                    approval.created_at.isoformat(),
                    expires_at,
                ),
            )

    def claim_pending(
        self,
        approval_id: str,
        target_status: str,
        now_iso: str,
    ) -> PendingApproval | None:
        """Atomic conditional transition pending -> target.

        SQLite guarantees a single winner across processes/connections:
        the UPDATE matches at most one row in status 'pending' that is not
        expired. Returns the transitioned approval for the winner, None for
        every loser (already processed / expired / unknown).
        """
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE pending_approvals SET status = ? "
                "WHERE approval_id = ? AND status = 'pending' "
                "AND (expires_at IS NULL OR expires_at > ?)",
                (target_status, approval_id, now_iso),
            )
            if cur.rowcount != 1:
                return None
            row = conn.execute(
                "SELECT * FROM pending_approvals WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
        return self._row_to_pending(row) if row is not None else None

    def expire_pending_rows(self, now_iso: str) -> list[str]:
        """Atomically expire all pending approvals past their expires_at."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT approval_id FROM pending_approvals "
                "WHERE status = 'pending' AND expires_at IS NOT NULL AND expires_at <= ?",
                (now_iso,),
            ).fetchall()
            ids = [str(r["approval_id"]) for r in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                conn.execute(
                    f"UPDATE pending_approvals SET status = 'expired' "
                    f"WHERE approval_id IN ({placeholders}) AND status = 'pending'",
                    ids,
                )
        return ids

    def expire_pending_by_id(self, approval_id: str, now_iso: str) -> bool:
        """Atomically expire a specific pending approval (status='pending' only)."""
        _ = now_iso
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE pending_approvals SET status = 'expired' "
                "WHERE approval_id = ? AND status = 'pending'",
                (approval_id,),
            )
            return cur.rowcount == 1

    def record_approval_event(
        self,
        event_id: str,
        approval_id: str,
        action: str,
        *,
        actor: str | None = None,
        created_at: str | None = None,
    ) -> bool:
        """Persist an approval action event. Returns True only on first insert."""
        from datetime import datetime as _dt

        created = created_at or _dt.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO approval_events "
                "(event_id, approval_id, action, actor, created_at) VALUES (?,?,?,?,?)",
                (event_id, approval_id, action, actor, created),
            )
            return cur.rowcount == 1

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

    def get_fill(self, fill_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM execution_fills WHERE fill_id = ?", (fill_id,)
            ).fetchone()
        return dict(row) if row else None

    def record_fill(
        self,
        *,
        fill_id: str,
        symbol: str,
        side: str,
        amount: Decimal,
        price: Decimal,
        fee_usdt: Decimal | None = None,
        intent_type: str,
        trace_id: str | None = None,
        realized_pnl: Decimal | None = None,
        filled_at: datetime | None = None,
        immutable: bool = False,
        venue_trade_id: str | None = None,
        venue_filled_at: str | None = None,
        fee_source: str = "",
        arrival_bbo_observation_id: str = "",
        arrival_bbo_received_at: str = "",
        arrival_slippage_bps: Decimal | None = None,
    ) -> bool:
        """Persist a fill. Returns True if a new row was written.

        When ``immutable=True`` (fill_immutable_v0), duplicate ``fill_id`` is an
        idempotent no-op — historical fields are never updated in place.

        HG12-C-LIVE-EXECUTION-TRUTH: ``filled_at`` stays the LOCAL PERSISTENCE
        clock; ``venue_filled_at`` carries the venue execution timestamp and the
        remaining keyword arguments carry the venue trade id, fee provenance and
        the arrival-BBO binding. All of them are optional and default to
        NULL / empty — a missing provenance value is never coerced to zero.
        """
        if immutable and self.get_fill(fill_id) is not None:
            return False
        ts = (filled_at or datetime.now(timezone.utc)).isoformat()
        sql = (
            """
            INSERT INTO execution_fills
            (fill_id, symbol, side, amount, price, fee_usdt, intent_type, trace_id, realized_pnl, filled_at,
             venue_trade_id, venue_filled_at, fee_source,
             arrival_bbo_observation_id, arrival_bbo_received_at, arrival_slippage_bps)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """
            if immutable
            else """
            INSERT OR REPLACE INTO execution_fills
            (fill_id, symbol, side, amount, price, fee_usdt, intent_type, trace_id, realized_pnl, filled_at,
             venue_trade_id, venue_filled_at, fee_source,
             arrival_bbo_observation_id, arrival_bbo_received_at, arrival_slippage_bps)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """
        )
        with self._connect() as conn:
            conn.execute(
                sql,
                (
                    fill_id,
                    symbol,
                    side,
                    str(amount),
                    str(price),
                    str(fee_usdt) if fee_usdt is not None else None,
                    intent_type,
                    trace_id,
                    str(realized_pnl) if realized_pnl is not None else None,
                    ts,
                    venue_trade_id or None,
                    venue_filled_at or None,
                    fee_source or None,
                    arrival_bbo_observation_id or None,
                    arrival_bbo_received_at or None,
                    (
                        str(arrival_slippage_bps)
                        if arrival_slippage_bps is not None
                        else None
                    ),
                ),
            )
        return True

    def list_fills(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_fills ORDER BY filled_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_fills_for_symbol(self, symbol: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_fills WHERE symbol = ? ORDER BY filled_at ASC",
                (symbol,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Audited fill corrections (G6 recovery). Original fill rows are never
    # deleted or updated; projection switches to "effective fills".
    # ------------------------------------------------------------------

    def create_fill_correction(
        self,
        *,
        original_fill_id: str,
        correction_type: str = "VOID",
        reason: str,
        source: str,
        evidence: str = "",
        correction_id: str | None = None,
    ) -> dict:
        """Persist an audited fill correction (VOID) without touching the fill.

        The original fill row stays immutable; OMS position projection and
        reconciliation use ``effective_fills_for_symbol`` which excludes
        voided fills. Raises when the fill is unknown or already voided.
        """

        if correction_type not in _FILL_CORRECTION_TYPES:
            raise ValueError(
                f"unsupported correction_type={correction_type!r} "
                f"(supported: {_FILL_CORRECTION_TYPES})"
            )
        if self.get_fill(original_fill_id) is None:
            raise ValueError(f"unknown fill_id={original_fill_id!r}")
        existing = self.list_fill_corrections()
        if any(
            c["original_fill_id"] == original_fill_id
            and c["correction_type"] == correction_type
            for c in existing
        ):
            raise ValueError(
                f"fill {original_fill_id!r} already has a "
                f"{correction_type} correction"
            )
        cid = correction_id or f"corr-{uuid4().hex[:12]}"
        ts = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO fill_corrections
                (correction_id, original_fill_id, correction_type, reason,
                 created_at, source, evidence)
                VALUES (?,?,?,?,?,?,?)
                """,
                (cid, original_fill_id, correction_type, reason, ts, source, evidence),
            )
        return {
            "correction_id": cid,
            "original_fill_id": original_fill_id,
            "correction_type": correction_type,
            "reason": reason,
            "created_at": ts,
            "source": source,
            "evidence": evidence,
        }

    def get_fill_correction(self, correction_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM fill_corrections WHERE correction_id = ?",
                (correction_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_fill_corrections(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM fill_corrections ORDER BY created_at ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def list_voided_fill_ids(self) -> frozenset[str]:
        return frozenset(
            c["original_fill_id"]
            for c in self.list_fill_corrections()
            if c["correction_type"] == "VOID"
        )

    def effective_fills_for_symbol(self, symbol: str) -> list[dict]:
        """Raw fills minus voided fills (used for OMS position projection)."""

        voided = self.list_voided_fill_ids()
        return [
            f for f in self.list_fills_for_symbol(symbol) if f["fill_id"] not in voided
        ]

    def save_order_status(
        self,
        *,
        order_id: str,
        symbol: str,
        status: OrderStatus | str,
        client_order_id: str | None = None,
        updated_at: datetime | None = None,
        internal_order_id: str | None = None,
        exchange_order_id: str | None = None,
    ) -> None:
        ts = (updated_at or datetime.now(timezone.utc)).isoformat()
        status_value = status.value if isinstance(status, OrderStatus) else str(status)
        existing = self.get_order(order_id)
        iid = internal_order_id
        eid = exchange_order_id
        if existing is not None:
            if iid is None:
                iid = existing.get("internal_order_id") or order_id
            if eid is None:
                eid = existing.get("exchange_order_id")
            if client_order_id is None:
                client_order_id = existing.get("client_order_id")
        else:
            iid = iid or order_id
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO oms_orders
                (order_id, symbol, status, client_order_id, updated_at,
                 internal_order_id, exchange_order_id)
                VALUES (?,?,?,?,?,?,?)
                """,
                (order_id, symbol, status_value, client_order_id, ts, iid, eid),
            )

    def bind_exchange_order_id(
        self,
        order_id: str,
        exchange_order_id: str,
        *,
        updated_at: datetime | None = None,
    ) -> None:
        row = self.get_order(order_id)
        if row is None:
            raise ValueError(f"unknown order_id={order_id!r}")
        self.save_order_status(
            order_id=order_id,
            symbol=row["symbol"],
            status=row["status"],
            client_order_id=row.get("client_order_id"),
            internal_order_id=row.get("internal_order_id") or order_id,
            exchange_order_id=exchange_order_id,
            updated_at=updated_at,
        )

    def get_order(self, order_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM oms_orders WHERE order_id = ?", (order_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_order_status(self, order_id: str) -> OrderStatus | None:
        row = self.get_order(order_id)
        if row is None:
            return None
        return OrderStatus(row["status"])

    def list_orders(
        self,
        *,
        statuses: frozenset[OrderStatus] | set[OrderStatus] | list[OrderStatus] | None = None,
    ) -> list[dict]:
        """List OMS orders, optionally filtered by lifecycle status."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM oms_orders ORDER BY updated_at ASC"
            ).fetchall()
        out = [dict(row) for row in rows]
        if statuses is None:
            return out
        allowed = {s.value if isinstance(s, OrderStatus) else str(s) for s in statuses}
        return [r for r in out if r["status"] in allowed]

    def recompute_position(
        self,
        symbol: str,
        *,
        protection: dict | None = None,
    ) -> Position | None:
        """Project open position for ``symbol`` from immutable fill history.

        ``protection`` (execution protection metadata from an OrderResult) is
        attached only on first projection (no existing position) so canonical
        fill projection never loses protective-order identity; existing
        positions keep their stored metadata unchanged. Position truth remains
        fill-history projection — protection is metadata, not a second authority.
        """
        fills = self.effective_fills_for_symbol(symbol)
        qty = Decimal("0")
        avg_entry = Decimal("0")
        opened_at: datetime | None = None
        signal_id = f"projected-{symbol}"

        for fill in fills:
            amount = Decimal(str(fill["amount"]))
            price = Decimal(str(fill["price"]))
            signed = amount if fill["side"] == "buy" else -amount
            if qty == 0:
                qty = signed
                avg_entry = price
                opened_at = datetime.fromisoformat(fill["filled_at"])
                signal_id = str(fill.get("trace_id") or fill["fill_id"])
            elif (qty > 0 and signed > 0) or (qty < 0 and signed < 0):
                new_qty = qty + signed
                avg_entry = (avg_entry * abs(qty) + price * abs(signed)) / abs(new_qty)
                qty = new_qty
            else:
                if abs(signed) < abs(qty):
                    qty = qty + signed
                elif abs(signed) == abs(qty):
                    qty = Decimal("0")
                    avg_entry = Decimal("0")
                    opened_at = None
                else:
                    remainder = abs(signed) - abs(qty)
                    qty = remainder if signed > 0 else -remainder
                    avg_entry = price
                    opened_at = datetime.fromisoformat(fill["filled_at"])
                    signal_id = str(fill.get("trace_id") or fill["fill_id"])

        existing = self.get_open_position_for_symbol(symbol)
        if qty == 0:
            if existing is not None:
                self.close_position(existing.position_id)
            return None

        side: str = "long" if qty > 0 else "short"
        size = abs(qty)
        now = datetime.now(timezone.utc)
        prot = protection or {}
        position = Position(
            position_id=existing.position_id if existing else f"pos-{symbol.replace('/', '_').lower()}",
            symbol=symbol,
            side=side,  # type: ignore[arg-type]
            size=size,
            entry_price=avg_entry,
            stop_loss_order_id=(
                existing.stop_loss_order_id
                if existing
                else prot.get("stop_loss_order_id")
            ),
            take_profit_order_ids=(
                list(existing.take_profit_order_ids)
                if existing
                else list(prot.get("take_profit_order_ids") or [])
            ),
            stop_loss_price=(
                existing.stop_loss_price
                if existing
                else prot.get("stop_loss_price")
            ),
            take_profit_price=(
                existing.take_profit_price
                if existing
                else prot.get("take_profit_price")
            ),
            trailing_pct=existing.trailing_pct if existing else None,
            trailing_anchor=existing.trailing_anchor if existing else None,
            signal_id=existing.signal_id if existing else signal_id,
            status="open",
            opened_at=existing.opened_at if existing else (opened_at or now),
            closed_at=None,
            leverage=existing.leverage if existing else int(prot.get("leverage") or 1),
            liquidation_price=(
                existing.liquidation_price
                if existing
                else prot.get("liquidation_price")
            ),
        )
        self.save_position(position)
        return position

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

    def save_execution_truth_state(self, result: object) -> None:
        """Persist Execution Truth startup result (ETAS §5)."""
        from datetime import datetime, timezone

        payload = {
            "truth_verified": bool(getattr(result, "truth_verified", False)),
            "opens_blocked": bool(getattr(result, "opens_blocked", True)),
            "recovery_state": str(
                getattr(getattr(result, "recovery_state", None), "value", getattr(result, "recovery_state", ""))
            ),
            "reconciliation_pass": bool(
                getattr(getattr(result, "reconciliation", None), "passed", False)
            ),
            "sev1_count": int(
                getattr(getattr(result, "reconciliation", None), "sev1_count", 0)
            ),
            "recover_count": int(getattr(result, "recover_count", 0)),
            "symbols_synced": list(getattr(result, "symbols_synced", ()) or ()),
            "error": getattr(result, "error", None),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.set_state("execution_truth_state", json.dumps(payload))

    def load_execution_truth_state(self) -> dict | None:
        raw = self.get_state("execution_truth_state", "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def save_safety_state(self, payload: dict) -> None:
        """Persist Safety Control Plane snapshot (SCAS §7 / Phase 2B-1)."""
        from datetime import datetime, timezone

        body = dict(payload)
        body.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
        self.set_state("safety_state", json.dumps(body))

    def load_safety_state(self) -> dict | None:
        raw = self.get_state("safety_state", "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def save_risk_state(self, payload: dict) -> None:
        """Persist Risk Control Plane snapshot (RCAS / Phase 3B)."""
        from datetime import datetime, timezone

        body = dict(payload)
        body.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        self.set_state("risk_state", json.dumps(body))

    def load_risk_state(self) -> dict | None:
        raw = self.get_state("risk_state", "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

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
