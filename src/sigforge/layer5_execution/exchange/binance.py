from __future__ import annotations

from decimal import Decimal
from typing import Any


class BinanceExchange:
    """ccxt-backed Binance adapter (spot + futures). Pass a client for tests."""

    def __init__(
        self,
        client: Any | None = None,
        api_key: str = "",
        api_secret: str = "",
        testnet: bool = True,
        market_type: str = "spot",
        exchange_id: str = "binance",
    ) -> None:
        self._market_type = market_type
        self._exchange_id = exchange_id
        self._exchange = client if client is not None else self._build(api_key, api_secret, testnet)

    def _build(self, api_key: str, api_secret: str, testnet: bool):
        from sigforge.core.exchange.ccxt_factory import create_execution_exchange

        return create_execution_exchange(
            exchange_id=self._exchange_id,
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
            market_type=self._market_type,  # type: ignore[arg-type]
        )

    @property
    def raw(self) -> Any:
        return self._exchange

    def fetch_balance_usdt(self) -> Decimal:
        balance = self._exchange.fetch_balance()
        free = balance.get("free", {}).get("USDT", 0)
        return Decimal(str(free))

    def fetch_ticker_price(self, symbol: str) -> Decimal:
        ticker = self._exchange.fetch_ticker(symbol)
        return Decimal(str(ticker["last"]))

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return Decimal(str(self._exchange.amount_to_precision(symbol, float(amount))))

    def price_to_precision(self, symbol: str, price: Decimal) -> Decimal:
        return Decimal(str(self._exchange.price_to_precision(symbol, float(price))))

    def set_leverage(self, symbol: str, leverage: int) -> None:
        if leverage <= 1:
            return
        self._exchange.set_leverage(leverage, symbol)

    def create_entry_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: Decimal,
        price: Decimal | None = None,
        client_order_id: str | None = None,
    ) -> dict:
        params: dict = {}
        if client_order_id:
            params["newClientOrderId"] = client_order_id
        if order_type == "market":
            return self._exchange.create_order(symbol, "market", side, float(amount), None, params)
        return self._exchange.create_order(
            symbol, "limit", side, float(amount), float(price), params
        )

    def create_stop_loss(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        limit_price = limit_price or stop_price
        params = {"stopPrice": float(stop_price)}
        return self._exchange.create_order(
            symbol, "STOP_LOSS_LIMIT", side, float(amount), float(limit_price), params
        )

    def create_take_profit(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        limit_price = limit_price or stop_price
        params = {"stopPrice": float(stop_price)}
        return self._exchange.create_order(
            symbol, "TAKE_PROFIT_LIMIT", side, float(amount), float(limit_price), params
        )

    def fetch_open_orders(self, symbol: str | None = None) -> list[dict]:
        if symbol:
            return self._exchange.fetch_open_orders(symbol)
        orders: list[dict] = []
        for sym in self._exchange.load_markets():
            if "/" not in sym:
                continue
            try:
                orders.extend(self._exchange.fetch_open_orders(sym))
            except Exception:
                continue
        return orders

    def fetch_order(self, order_id: str, symbol: str) -> dict:
        return self._exchange.fetch_order(order_id, symbol)

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        return self._exchange.cancel_order(order_id, symbol)

    def order_is_open(self, order_id: str, symbol: str) -> bool:
        try:
            order = self.fetch_order(order_id, symbol)
        except Exception:
            return False
        return str(order.get("status", "")).lower() in {"open", "new", "partially_filled"}

    def order_is_filled(self, order_id: str, symbol: str) -> bool:
        try:
            order = self.fetch_order(order_id, symbol)
        except Exception:
            return False
        return str(order.get("status", "")).lower() in {"closed", "filled"}
