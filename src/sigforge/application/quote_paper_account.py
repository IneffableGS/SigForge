"""Stateful paper account filled on recorded per-second quotes (research / paper only).

Orders are stored when submitted and filled later by ``settle(now_s)`` against
the quotes that actually arrived after the decision (``quote_fill_model``:
market orders take the touch up to its size, limits fill as maker only on a
strict trade-through). Positions, realized PnL and fees are derived from the
stored fills, never kept as a second mutable state.

Data gaps fail closed: when the first usable quote is more than
``max_quote_gap_s`` after the order could have arrived (collector restart,
host sleep), the order is rejected as ``STALE_QUOTES`` instead of being filled
at a price from after the gap.

Paper evidence only: never Execution truth, never an order to a venue.
"""
from __future__ import annotations

import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

from sigforge.application.quote_fill_model import (
    FeeSchedule,
    Quote,
    simulate_limit_order,
    simulate_market_order,
)

Side = Literal["buy", "sell"]
QuoteSource = Callable[[str, int, int], list[Quote]]
_FLAT = 1e-12  # |qty| below this is flat (float netting residue)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_orders (
    order_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL,
    order_type TEXT NOT NULL, limit_price REAL, ttl_s INTEGER, decision_ts_s INTEGER NOT NULL,
    status TEXT NOT NULL, reason TEXT, created_utc TEXT NOT NULL, client_ref TEXT
);
CREATE TABLE IF NOT EXISTS paper_fills (
    fill_id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES paper_orders(order_id),
    symbol TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL,
    fee REAL NOT NULL, liquidity TEXT NOT NULL, ts_s INTEGER NOT NULL, decision_mid REAL
);
"""
_ORDER_COLUMNS = ("order_id", "symbol", "side", "qty", "order_type", "limit_price", "ttl_s",
                  "decision_ts_s", "status", "reason", "created_utc", "client_ref")
_FILL_COLUMNS = ("fill_id", "order_id", "symbol", "side", "qty", "price", "fee", "liquidity", "ts_s",
                 "decision_mid")
# Columns added after the first schema: (table, column, declaration).
_ADDED_COLUMNS = (("paper_orders", "client_ref", "TEXT"), ("paper_fills", "decision_mid", "REAL"))


def stream_store_quotes(store) -> QuoteSource:
    """Quote source over ``layer1_data.stream_accumulation.MarketStreamStore``."""

    def load(symbol: str, start_s: int, end_s: int) -> list[Quote]:
        return [Quote(ts_s=r["ts_s"], bid=r["bid"], bid_qty=r["bid_qty"], ask=r["ask"], ask_qty=r["ask_qty"],
                      high=r["high"], low=r["low"])
                for r in store.load(symbol, start_s=start_s, end_s=end_s)]

    return load


def _with_slippage(fill: dict) -> dict:
    mid = fill["decision_mid"]
    sign = 1 if fill["side"] == "buy" else -1
    return {**fill, "slippage_bps": sign * (fill["price"] - mid) / mid * 10_000 if mid else None}


@dataclass(frozen=True)
class Position:
    symbol: str
    qty: float  # signed: > 0 long, < 0 short
    avg_entry: float | None
    realized_pnl: float
    fees: float


class QuotePaperAccount:
    def __init__(
        self,
        db_path: str | Path,
        quotes: QuoteSource,
        *,
        fees: FeeSchedule = FeeSchedule(),
        latency_s: int = 1,
        max_quote_gap_s: int = 5,
    ) -> None:
        self._db = Path(db_path)
        self._db.parent.mkdir(parents=True, exist_ok=True)
        self._quotes = quotes
        self._fees = fees
        self._latency_s = latency_s
        self._max_gap_s = max_quote_gap_s
        with closing(self._connect()) as conn, conn:
            conn.executescript(_SCHEMA)
            for table, column, decl in _ADDED_COLUMNS:
                if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db)

    def _submit(self, symbol: str, side: Side, qty: float, order_type: str, *, decision_ts_s: int,
                limit_price: float | None = None, ttl_s: int | None = None,
                client_ref: str | None = None) -> str:
        if side not in ("buy", "sell"):
            raise ValueError(f"side must be buy or sell: {side!r}")
        if not qty > 0:
            raise ValueError(f"quantity must be positive: {qty!r}")
        order_id = uuid.uuid4().hex
        with closing(self._connect()) as conn, conn:
            conn.execute(
                f"INSERT INTO paper_orders ({', '.join(_ORDER_COLUMNS)}) VALUES ({', '.join('?' * len(_ORDER_COLUMNS))})",
                (order_id, symbol, side, qty, order_type, limit_price, ttl_s, decision_ts_s, "OPEN", None,
                 datetime.now(timezone.utc).isoformat(), client_ref),
            )
        return order_id

    def submit_market(self, symbol: str, side: Side, qty: float, *, decision_ts_s: int,
                      client_ref: str | None = None) -> str:
        """``client_ref`` links the order to the caller's decision / intent id (cost attribution)."""
        return self._submit(symbol, side, qty, "market", decision_ts_s=decision_ts_s, client_ref=client_ref)

    def submit_limit(self, symbol: str, side: Side, qty: float, limit_price: float, *, ttl_s: int,
                     decision_ts_s: int, client_ref: str | None = None) -> str:
        if not limit_price > 0:
            raise ValueError(f"limit price must be positive: {limit_price!r}")
        if not ttl_s > 0:
            raise ValueError(f"ttl must be positive: {ttl_s!r}")
        return self._submit(symbol, side, qty, "limit", decision_ts_s=decision_ts_s,
                            limit_price=limit_price, ttl_s=ttl_s, client_ref=client_ref)

    def orders(self, status: str | None = None) -> list[dict]:
        query = f"SELECT {', '.join(_ORDER_COLUMNS)} FROM paper_orders"
        args: tuple = ()
        if status is not None:
            query += " WHERE status=?"
            args = (status,)
        with closing(self._connect()) as conn:
            return [dict(zip(_ORDER_COLUMNS, row)) for row in conn.execute(query + " ORDER BY decision_ts_s", args)]

    def fills(self) -> list[dict]:
        """Stored fills plus ``slippage_bps``: the fill against the mid at the decision, signed
        so that a positive value is a cost (implementation shortfall, fees excluded)."""
        with closing(self._connect()) as conn:
            rows = conn.execute(f"SELECT {', '.join(_FILL_COLUMNS)} FROM paper_fills ORDER BY ts_s, rowid")
            fills = [dict(zip(_FILL_COLUMNS, row)) for row in rows]
        return [_with_slippage(fill) for fill in fills]

    def settle(self, now_s: int) -> list[dict]:
        """Fill or close every open order with the quotes known up to ``now_s``; returns new fills."""
        new_fills = []
        for order in self.orders("OPEN"):
            arrival = order["decision_ts_s"] + self._latency_s
            if now_s < arrival:
                continue
            window = self._quotes(order["symbol"], order["decision_ts_s"] - self._max_gap_s, now_s)
            quotes = [q for q in window if q.ts_s >= arrival]
            known = [q for q in window if q.ts_s <= order["decision_ts_s"] and q.bid is not None and q.ask is not None]
            order = {**order, "decision_mid": (known[-1].bid + known[-1].ask) / 2 if known else None}
            if order["order_type"] == "market":
                status, reason, fill = self._settle_market(order, quotes, now_s)
            else:
                status, reason, fill = self._settle_limit(order, quotes, now_s)
            if status == "OPEN":
                continue
            with closing(self._connect()) as conn, conn:
                conn.execute("UPDATE paper_orders SET status=?, reason=? WHERE order_id=?",
                             (status, reason, order["order_id"]))
                if fill is not None:
                    conn.execute(
                        f"INSERT INTO paper_fills ({', '.join(_FILL_COLUMNS)}) "
                        f"VALUES ({', '.join('?' * len(_FILL_COLUMNS))})",
                        tuple(fill[c] for c in _FILL_COLUMNS),
                    )
                    new_fills.append(_with_slippage(fill))
        return new_fills

    def _fill_row(self, order: dict, sim) -> dict:
        return {"fill_id": uuid.uuid4().hex, "order_id": order["order_id"], "symbol": order["symbol"],
                "side": order["side"], "qty": sim.filled_qty, "price": sim.avg_price, "fee": sim.fee,
                "liquidity": sim.liquidity, "ts_s": sim.ts_s, "decision_mid": order["decision_mid"]}

    def _settle_market(self, order: dict, quotes: list[Quote], now_s: int):
        arrival = order["decision_ts_s"] + self._latency_s
        sim = simulate_market_order(order["side"], order["qty"], quotes, decision_ts_s=order["decision_ts_s"],
                                    latency_s=self._latency_s, fees=self._fees)
        if sim.ts_s is None:
            if now_s - arrival <= self._max_gap_s:
                return "OPEN", None, None  # the quote may still arrive
            return "REJECTED", "STALE_QUOTES", None
        if sim.ts_s - arrival > self._max_gap_s:
            return "REJECTED", "STALE_QUOTES", None
        if sim.filled_qty < order["qty"]:
            # Market orders do not rest: the part beyond the top-of-book size is cancelled.
            return "PARTIALLY_FILLED", sim.reason, self._fill_row(order, sim)
        return "FILLED", sim.reason, self._fill_row(order, sim)

    def _settle_limit(self, order: dict, quotes: list[Quote], now_s: int):
        arrival = order["decision_ts_s"] + self._latency_s
        if not quotes or quotes[0].ts_s - arrival > self._max_gap_s:
            if now_s - arrival <= self._max_gap_s:
                return "OPEN", None, None
            return "REJECTED", "STALE_QUOTES", None
        sim = simulate_limit_order(order["side"], order["qty"], order["limit_price"], quotes,
                                   decision_ts_s=order["decision_ts_s"], ttl_s=order["ttl_s"],
                                   latency_s=self._latency_s, fees=self._fees)
        if sim.ts_s is not None:
            status = "FILLED" if sim.filled_qty >= order["qty"] else "PARTIALLY_FILLED"
            return status, sim.reason, self._fill_row(order, sim)
        if now_s > arrival + order["ttl_s"]:
            return "EXPIRED", "LIMIT_EXPIRED", None
        return "OPEN", None, None

    def positions(self) -> dict[str, Position]:
        """Average-price netting over the stored fills, per symbol."""
        state: dict[str, list[float]] = {}  # symbol -> [qty, avg, realized, fees]
        for fill in self.fills():
            qty, avg, realized, fees = state.get(fill["symbol"], [0.0, 0.0, 0.0, 0.0])
            signed = fill["qty"] if fill["side"] == "buy" else -fill["qty"]
            price = fill["price"]
            fees += fill["fee"]
            if abs(qty) < _FLAT or (qty > 0) == (signed > 0):
                avg = (avg * abs(qty) + price * abs(signed)) / (abs(qty) + abs(signed))
                qty += signed
            else:
                closed = min(abs(qty), abs(signed))
                realized += closed * (price - avg) * (1 if qty > 0 else -1)
                remainder = qty + signed
                if abs(remainder) < _FLAT:
                    qty = 0.0
                elif (remainder > 0) == (qty > 0):
                    qty = remainder
                else:  # flipped: the rest opens at this price
                    qty, avg = remainder, price
            state[fill["symbol"]] = [qty, avg, realized, fees]
        return {
            symbol: Position(symbol, qty, avg if abs(qty) >= _FLAT else None, realized, fees)
            for symbol, (qty, avg, realized, fees) in state.items()
        }
