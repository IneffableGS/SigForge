"""WP-08 Fill Recovery — reconcile Submitted/PartialFilled via OMS.record_fill only."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.contracts.order_lifecycle import OrderStatus

if TYPE_CHECKING:
    from sigforge.layer5_execution.exchange.base import ExchangeClient
    from sigforge.layer5_execution.oms import OrderManagementSystem

_RECOVERABLE = frozenset({OrderStatus.SUBMITTED, OrderStatus.PARTIAL_FILLED})


class FillRecovery:
    """Restart fill reconciliation. Never bypasses OMS.record_fill."""

    def __init__(
        self,
        oms: OrderManagementSystem,
        exchange: ExchangeClient,
        *,
        recovery_v0: bool = False,
    ) -> None:
        self.oms = oms
        self.exchange = exchange
        self.recovery_v0 = bool(recovery_v0)

    def recover_open_orders(self, *, intent_type: str = "open_long") -> int:
        if not self.recovery_v0:
            return 0
        if self.oms.repository is None:
            raise RuntimeError("FillRecovery requires OMS.repository")
        total = 0
        for row in self.oms.repository.list_orders(
            statuses=_RECOVERABLE,
        ):
            total += self.recover_order(row["order_id"], intent_type=intent_type)
        return total

    def recover_order(
        self,
        order_id: str,
        *,
        intent_type: str | None = None,
    ) -> int:
        if not self.recovery_v0:
            return 0
        if self.oms.repository is None:
            raise RuntimeError("FillRecovery requires OMS.repository")
        row = self.oms.repository.get_order(order_id)
        if row is None:
            return 0
        status = OrderStatus(row["status"])
        if status not in _RECOVERABLE:
            return 0

        symbol = row["symbol"]
        client_order_id = row.get("client_order_id")
        exchange_order_id = row.get("exchange_order_id")
        venue_order_id = exchange_order_id or None
        effective_intent = (
            intent_type
            if intent_type is not None
            else self._resolve_intent_type(row)
        )
        wrote = 0
        for fill in self.exchange.fill_stream(
            symbol,
            order_id=venue_order_id,
            client_order_id=client_order_id,
        ):
            fill_id = self._fill_id(order_id, fill)
            amount = Decimal(str(fill.get("amount") or 0))
            price = Decimal(str(fill.get("price") or 0))
            side = str(fill.get("side") or "buy")
            if amount <= 0:
                continue
            if self.oms.record_fill(
                fill_id=fill_id,
                symbol=symbol,
                side=side,
                amount=amount,
                price=price,
                intent_type=effective_intent,
                trace_id=order_id,
            ):
                wrote += 1

        self._refresh_order_status(
            order_id,
            symbol,
            client_order_id,
            exchange_order_id=exchange_order_id,
        )
        return wrote

    @staticmethod
    def _resolve_intent_type(row: dict) -> str:
        """Deterministic intent for recovery without an explicit caller value.

        close/reduce-only orders (cleanup/reduce clientOrderIds) must never be
        recovered as open_long; unknown context falls back to open_long (the
        legacy default for open orders).
        """

        client_order_id = str(row.get("client_order_id") or "").lower()
        if "cleanup" in client_order_id or "reduce" in client_order_id:
            return "force_reduce"
        return "open_long"

    def _fill_id(self, order_id: str, fill: dict) -> str:
        trade_id = fill.get("trade_id") or fill.get("fill_id")
        if trade_id:
            return f"recovery:{order_id}:{trade_id}"
        # Fake fill_stream uses order id; stable recovery key is still unique per order.
        return f"recovery:{order_id}:{fill.get('id') or 'fill'}"

    def _refresh_order_status(
        self,
        order_id: str,
        symbol: str,
        client_order_id: str | None,
        *,
        exchange_order_id: str | None = None,
    ) -> None:
        order = self.exchange.query_order(
            symbol,
            order_id=exchange_order_id or None,
            client_order_id=client_order_id,
        )
        if order is None:
            return
        status = str(order.get("status", "")).lower()
        filled = Decimal(str(order.get("filled") or 0))
        amount = Decimal(str(order.get("amount") or 0))
        current = self.oms.repository.get_order_status(order_id)
        if current is None or current not in _RECOVERABLE:
            return
        if status in {"closed", "filled"} or (amount > 0 and filled >= amount):
            if current != OrderStatus.FILLED:
                self.oms.transition_order(order_id, OrderStatus.FILLED)
        elif filled > 0 and current == OrderStatus.SUBMITTED:
            self.oms.transition_order(order_id, OrderStatus.PARTIAL_FILLED)
