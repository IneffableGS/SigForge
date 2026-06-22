from __future__ import annotations

from decimal import Decimal
from typing import Protocol, runtime_checkable


@runtime_checkable
class ExchangeClient(Protocol):
    """Abstraction over a trading venue. OMS/Protector depend only on this."""

    def fetch_balance_usdt(self) -> Decimal: ...

    def fetch_ticker_price(self, symbol: str) -> Decimal: ...

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal: ...

    def price_to_precision(self, symbol: str, price: Decimal) -> Decimal: ...

    def set_leverage(self, symbol: str, leverage: int) -> None: ...

    def create_entry_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: Decimal,
        price: Decimal | None = None,
        client_order_id: str | None = None,
    ) -> dict: ...

    def create_stop_loss(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict: ...

    def create_take_profit(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict: ...

    def fetch_open_orders(self, symbol: str | None = None) -> list[dict]: ...

    def fetch_order(self, order_id: str, symbol: str) -> dict: ...

    def cancel_order(self, order_id: str, symbol: str) -> dict: ...

    def order_is_open(self, order_id: str, symbol: str) -> bool: ...

    def order_is_filled(self, order_id: str, symbol: str) -> bool: ...
