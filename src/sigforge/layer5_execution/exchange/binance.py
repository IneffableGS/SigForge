from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

_CLIENT_ORDER_ID_MAX = 36
_SAFE_CLIENT_ORDER_ID = re.compile(r"[^a-zA-Z0-9_-]")


def stable_client_order_id(business_key: str) -> str:
    """Deterministic Binance-safe clientOrderId from a business key (intent/command)."""
    cleaned = _SAFE_CLIENT_ORDER_ID.sub("", business_key or "")
    if 1 <= len(cleaned) <= _CLIENT_ORDER_ID_MAX:
        return cleaned
    return hashlib.sha256((business_key or "").encode("utf-8")).hexdigest()[
        :_CLIENT_ORDER_ID_MAX
    ]


class BinanceExchange:
    """ccxt-backed Binance adapter (spot + futures). Pass a client for tests.

    Pure execution: submit / cancel / query / fill_stream. Never writes
    Repository fills/positions or publishes Outcome.
    """

    def __init__(
        self,
        client: Any | None = None,
        api_key: str = "",
        api_secret: str = "",
        testnet: bool = True,
        market_type: str = "spot",
        exchange_id: str = "binance",
        *,
        adapter_idempotency_v0: bool = False,
    ) -> None:
        self._market_type = market_type
        self._exchange_id = exchange_id
        self.adapter_idempotency_v0 = bool(adapter_idempotency_v0)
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

    def fetch_position_size(self, symbol: str) -> Decimal:
        """Signed net position from venue (futures contracts or spot base balance)."""
        if hasattr(self._exchange, "fetch_positions"):
            try:
                positions = self._exchange.fetch_positions([symbol])
            except TypeError:
                positions = self._exchange.fetch_positions()
            for pos in positions or []:
                if pos.get("symbol") != symbol:
                    continue
                contracts = pos.get("contracts")
                if contracts is None:
                    contracts = pos.get("positionAmt") or pos.get("amount") or 0
                size = Decimal(str(contracts))
                side = str(pos.get("side") or "").lower()
                if side == "short" and size > 0:
                    return -size
                if side == "long" and size > 0:
                    return size
                return size
        balance = self._exchange.fetch_balance()
        base = symbol.split("/")[0] if "/" in symbol else symbol
        total = balance.get("total", {}).get(base, 0)
        return Decimal(str(total or 0))

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return Decimal(str(self._exchange.amount_to_precision(symbol, float(amount))))

    def price_to_precision(self, symbol: str, price: Decimal) -> Decimal:
        return Decimal(str(self._exchange.price_to_precision(symbol, float(price))))

    def set_leverage(self, symbol: str, leverage: int) -> None:
        if leverage <= 1:
            return
        self._exchange.set_leverage(leverage, symbol)

    def client_order_id_for(self, business_key: str) -> str:
        return stable_client_order_id(business_key)

    @staticmethod
    def _is_order_not_found(exc: BaseException) -> bool:
        """True only for venue not-found; transient/API errors must propagate."""
        name = type(exc).__name__
        if name in {"OrderNotFound", "OrderNotFoundError"}:
            return True
        msg = str(exc).lower()
        return "order not found" in msg or "unknown order" in msg

    def query_order(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> dict | None:
        try:
            if order_id:
                return self._exchange.fetch_order(order_id, symbol)
            if client_order_id:
                return self._exchange.fetch_order(
                    None,
                    symbol,
                    {"origClientOrderId": client_order_id},
                )
        except Exception as exc:
            if self._is_order_not_found(exc):
                return None
            raise
        return None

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
    ) -> dict:
        cid = client_order_id
        if business_key:
            cid = stable_client_order_id(business_key)
        elif cid and self.adapter_idempotency_v0:
            cid = stable_client_order_id(cid)
        return self.create_entry_order(
            symbol,
            side,
            order_type,
            amount,
            price,
            client_order_id=cid,
        )

    def create_entry_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        amount: Decimal,
        price: Decimal | None = None,
        client_order_id: str | None = None,
    ) -> dict:
        cid = client_order_id
        if cid and self.adapter_idempotency_v0:
            cid = stable_client_order_id(cid)
            existing = self.query_order(symbol, client_order_id=cid)
            if existing is not None:
                return existing

        params: dict = {}
        if cid:
            params["newClientOrderId"] = cid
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

    def fill_stream(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> Iterator[dict]:
        """MVP fill stream via query poll (WS deferred). Yields only; never persists."""
        order = self.query_order(
            symbol, order_id=order_id, client_order_id=client_order_id
        )
        if order is None:
            return
        status = str(order.get("status", "")).lower()
        filled = float(order.get("filled") or 0)
        if status in {"closed", "filled"} or filled > 0:
            yield {
                "id": order.get("id"),
                "clientOrderId": order.get("clientOrderId") or client_order_id,
                "symbol": symbol,
                "side": order.get("side"),
                "amount": order.get("filled") or order.get("amount"),
                "price": order.get("average") or order.get("price"),
                "status": order.get("status"),
            }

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
