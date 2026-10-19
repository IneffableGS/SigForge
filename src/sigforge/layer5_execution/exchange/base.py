from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Protocol, runtime_checkable


@runtime_checkable
class ExchangeClient(Protocol):
    """Abstraction over a trading venue. OMS/Protector depend only on this.

    WP-07 aligns semantics with submit / cancel / query / fill_stream while
    keeping legacy create_entry_order / fetch_order for Fake + OMS compatibility.
    Adapters must not write Repository fills/positions or publish Outcome.
    """

    def fetch_balance_usdt(self) -> Decimal: ...

    def fetch_total_balance_usdt(self) -> Decimal:
        """Wallet/collateral total USDT (distinct from free)."""
        ...

    def fetch_ticker_price(self, symbol: str) -> Decimal: ...

    def fetch_position_size(self, symbol: str) -> Decimal:
        """Signed net position size (long+, short-, flat=0)."""
        ...

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal: ...

    def amount_to_precision_ceil(self, symbol: str, amount: Decimal) -> Decimal: ...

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
        *,
        reduce_only: bool = False,
    ) -> dict: ...

    def submit_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: Decimal,
        price: Decimal | None = None,
        *,
        business_key: str | None = None,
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

    def query_order(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> dict | None: ...

    def cancel_order(self, order_id: str, symbol: str) -> dict: ...

    def fill_stream(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> Iterator[dict]: ...

    def order_is_open(self, order_id: str, symbol: str) -> bool: ...

    def order_is_filled(self, order_id: str, symbol: str) -> bool: ...
