from __future__ import annotations

import itertools
from decimal import Decimal


class FakeExchange:
    """In-memory ExchangeClient for tests and paper trading. Never touches network."""

    def __init__(
        self,
        balance: Decimal = Decimal("1000"),
        prices: dict[str, Decimal] | None = None,
    ) -> None:
        self._balance = balance
        self._prices: dict[str, Decimal] = prices or {}
        self._orders: dict[str, dict] = {}
        self._ids = itertools.count(1)
        self.leverage_calls: list[tuple[str, int]] = []

    def set_price(self, symbol: str, price: Decimal) -> None:
        self._prices[symbol] = price

    def fetch_balance_usdt(self) -> Decimal:
        return self._balance

    def fetch_ticker_price(self, symbol: str) -> Decimal:
        return self._prices.get(symbol, Decimal("0"))

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return amount.quantize(Decimal("0.00001"))

    def price_to_precision(self, symbol: str, price: Decimal) -> Decimal:
        return price.quantize(Decimal("0.01"))

    def set_leverage(self, symbol: str, leverage: int) -> None:
        self.leverage_calls.append((symbol, leverage))

    def _new_order(self, symbol: str, side: str, amount: Decimal, status: str, price: Decimal) -> dict:
        order_id = f"ord-{next(self._ids)}"
        order = {
            "id": order_id,
            "symbol": symbol,
            "side": side,
            "amount": float(amount),
            "price": float(price),
            "average": float(price),
            "status": status,
        }
        self._orders[order_id] = order
        return order

    def create_entry_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: Decimal,
        price: Decimal | None = None,
        client_order_id: str | None = None,
    ) -> dict:
        fill_price = price if price is not None else self.fetch_ticker_price(symbol)
        order = self._new_order(symbol, side, amount, "closed", fill_price)
        if client_order_id:
            order["clientOrderId"] = client_order_id
        return order

    def create_stop_loss(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        return self._new_order(symbol, side, amount, "open", stop_price)

    def create_take_profit(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        return self._new_order(symbol, side, amount, "open", stop_price)

    def fetch_open_orders(self, symbol: str | None = None) -> list[dict]:
        return [
            order
            for order in self._orders.values()
            if order["status"] == "open" and (symbol is None or order["symbol"] == symbol)
        ]

    def fetch_order(self, order_id: str, symbol: str) -> dict:
        return self._orders[order_id]

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        order = self._orders[order_id]
        order["status"] = "canceled"
        return order

    def fill_order(self, order_id: str) -> None:
        self._orders[order_id]["status"] = "closed"

    def order_is_open(self, order_id: str, symbol: str) -> bool:
        order = self._orders.get(order_id)
        if order is None:
            return False
        return order["status"] in {"open", "new", "partially_filled"}

    def order_is_filled(self, order_id: str, symbol: str) -> bool:
        order = self._orders.get(order_id)
        if order is None:
            return False
        return order["status"] in {"closed", "filled"}
