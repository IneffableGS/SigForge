from __future__ import annotations

import itertools
import time
from collections.abc import Iterator
from decimal import Decimal

from sigforge.layer5_execution.exchange.binance import (
    stable_client_order_id,
    validate_idempotent_order_match,
)


class FakeExchange:
    """In-memory ExchangeClient for tests and paper trading. Never touches network.

    WP-07: submit / query / fill_stream compatible; adapter_idempotency_v0 default OFF
    so G01-B create_entry_order behavior is unchanged.
    """

    def __init__(
        self,
        balance: Decimal = Decimal("1000"),
        prices: dict[str, Decimal] | None = None,
        *,
        adapter_idempotency_v0: bool = False,
    ) -> None:
        self._balance = balance
        self._total_balance = balance
        self._prices: dict[str, Decimal] = prices or {}
        self._orders: dict[str, dict] = {}
        self._by_client_id: dict[str, str] = {}
        self._position_sizes: dict[str, Decimal] = {}
        self.fill_fee: Decimal | None = None
        self._ids = itertools.count(1)
        self.leverage_calls: list[tuple[str, int]] = []
        self.adapter_idempotency_v0 = bool(adapter_idempotency_v0)
        self.fail_fetch_position: bool = False
        self.fail_cancel: bool = False
        self.fail_stop_loss: bool = False
        self.fail_entry: bool = False
        self.fail_conditional_cancel: bool = False
        self._conditional_orders: dict[str, dict] = {}

    def set_price(self, symbol: str, price: Decimal) -> None:
        self._prices[symbol] = price

    def set_position_size(self, symbol: str, size: Decimal) -> None:
        self._position_sizes[symbol] = size

    def fetch_position_size(self, symbol: str) -> Decimal:
        if self.fail_fetch_position:
            raise RuntimeError("venue position unavailable")
        return self._position_sizes.get(symbol, Decimal("0"))

    def fetch_balance_usdt(self) -> Decimal:
        return self._balance

    def fetch_total_balance_usdt(self) -> Decimal:
        return self._total_balance

    def fetch_ticker_price(self, symbol: str) -> Decimal:
        return self._prices.get(symbol, Decimal("0"))

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return amount.quantize(Decimal("0.00001"))

    def amount_to_precision_ceil(self, symbol: str, amount: Decimal) -> Decimal:
        from decimal import ROUND_CEILING

        return amount.quantize(Decimal("0.00001"), rounding=ROUND_CEILING)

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
            "filled": float(amount) if status in {"closed", "filled"} else 0.0,
            "timestamp": int(time.time() * 1000),
            "fee": self.fill_fee,
        }
        self._orders[order_id] = order
        return order

    def query_order(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> dict | None:
        if order_id:
            order = self._orders.get(order_id)
            if order is None or order.get("symbol") != symbol:
                return None
            return order
        if client_order_id:
            mapped = self._by_client_id.get(client_order_id)
            if mapped is None:
                return None
            order = self._orders.get(mapped)
            if order is None or order.get("symbol") != symbol:
                return None
            return order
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
        *,
        reduce_only: bool = False,
        position_side: str | None = None,
    ) -> dict:
        if self.fail_entry:
            raise RuntimeError("entry order failed")
        cid = client_order_id
        if cid and self.adapter_idempotency_v0:
            cid = stable_client_order_id(cid)
            existing = self.query_order(symbol, client_order_id=cid)
            if existing is not None:
                validate_idempotent_order_match(
                    requested_symbol=symbol,
                    requested_side=side,
                    requested_reduce_only=reduce_only,
                    existing=existing,
                )
                return existing

        fill_price = price if price is not None else self.fetch_ticker_price(symbol)
        order = self._new_order(symbol, side, amount, "closed", fill_price)
        if position_side:
            order.setdefault("info", {})["positionSide"] = position_side
        if cid:
            order["clientOrderId"] = cid
            self._by_client_id[cid] = order["id"]
        if reduce_only:
            order["reduceOnly"] = True
            pos = self._position_sizes.get(symbol, Decimal("0"))
            side_l = side.lower()
            if pos > 0 and side_l == "sell":
                self._position_sizes[symbol] = max(Decimal("0"), pos - amount)
            elif pos < 0 and side_l == "buy":
                self._position_sizes[symbol] = min(Decimal("0"), pos + amount)
            else:
                raise RuntimeError(
                    f"reduce_only side mismatch: pos={pos} side={side}"
                )
        return order

    def create_stop_loss(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        if self.fail_stop_loss:
            raise RuntimeError("stop-loss placement failed")
        oid = f"ord-{next(self._ids)}"
        self._register_conditional(
            oid, symbol, "STOP_MARKET", side, stop_price, amount
        )
        return {
            "id": oid,
            "symbol": symbol,
            "side": side,
            "status": "open",
            "amount": float(amount),
            "price": float(stop_price),
            "average": None,
            "info": {"algoStatus": "NEW"},
        }

    def create_take_profit(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        oid = f"ord-{next(self._ids)}"
        self._register_conditional(
            oid, symbol, "TAKE_PROFIT_MARKET", side, stop_price, amount
        )
        return {
            "id": oid,
            "symbol": symbol,
            "side": side,
            "status": "open",
            "amount": float(amount),
            "price": float(stop_price),
            "average": None,
            "info": {"algoStatus": "NEW"},
        }

    def _register_conditional(
        self,
        order_id: str,
        symbol: str,
        order_type: str,
        side: str,
        trigger: Decimal,
        amount: Decimal,
    ) -> None:
        self._conditional_orders[str(order_id)] = {
            "algoId": order_id,
            "orderType": order_type,
            "side": str(side).upper(),
            "triggerPrice": str(trigger),
            "reduceOnly": True,
            "positionSide": "BOTH",
            "algoStatus": "NEW",
            "symbol": symbol,
            "amount": float(amount),
            "price": float(trigger),
            "average": None,
        }

    def fetch_open_conditional_orders(self, symbol: str | None = None) -> list[dict]:
        return [
            dict(o)
            for o in self._conditional_orders.values()
            if o["algoStatus"] == "NEW"
            and (symbol is None or o["symbol"] == symbol)
        ]

    def cancel_conditional_order(self, symbol: str, algo_id) -> dict:
        if self.fail_conditional_cancel:
            raise RuntimeError("conditional cancel failed")
        key = str(algo_id)
        if key not in self._conditional_orders:
            raise RuntimeError("conditional order not found")
        self._conditional_orders[key]["algoStatus"] = "CANCELED"
        return {"code": 200, "msg": "ok"}

    def fetch_open_orders(self, symbol: str | None = None) -> list[dict]:
        return [
            order
            for order in self._orders.values()
            if order["status"] == "open" and (symbol is None or order["symbol"] == symbol)
        ]

    def fetch_order(self, order_id: str, symbol: str) -> dict:
        if order_id in self._orders:
            return self._orders[order_id]
        cond = self._conditional_orders.get(order_id)
        if cond is not None:
            algo_status = str(cond.get("algoStatus", "NEW"))
            status = (
                "filled"
                if algo_status in {"FILLED", "CLOSED"}
                else ("canceled" if algo_status == "CANCELED" else "open")
            )
            return {
                "id": order_id,
                "algoId": cond.get("algoId"),
                "symbol": cond.get("symbol", symbol),
                "side": str(cond.get("side", "")).lower(),
                "amount": cond.get("amount"),
                "price": cond.get("price"),
                "average": cond.get("average"),
                "status": status,
                "info": {"algoStatus": algo_status},
            }
        raise KeyError(order_id)

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        if self.fail_cancel:
            raise RuntimeError("cancel failed")
        cond = self._conditional_orders.get(order_id)
        if cond is not None:
            cond["algoStatus"] = "CANCELED"
            return cond
        order = self._orders[order_id]
        order["status"] = "canceled"
        return order

    def fill_stream(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> Iterator[dict]:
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

    def fill_order(self, order_id: str) -> None:
        cond = self._conditional_orders.get(order_id)
        if cond is not None:
            # A filled STOP/TP is a reduce-only fill: it reduces/closes the
            # venue position at the trigger price (mirrors the real adapter's
            # algo-namespace fill semantics).
            cond["algoStatus"] = "FILLED"
            cond["average"] = cond.get("price")
            side = str(cond.get("side", "")).lower()
            amount = Decimal(str(cond.get("amount") or 0))
            symbol = str(cond.get("symbol", ""))
            pos = self._position_sizes.get(symbol, Decimal("0"))
            if side == "sell" and pos > 0:
                self._position_sizes[symbol] = max(Decimal("0"), pos - amount)
            elif side == "buy" and pos < 0:
                self._position_sizes[symbol] = min(Decimal("0"), pos + amount)
            return
        self._orders[order_id]["status"] = "closed"
        self._orders[order_id]["filled"] = float(self._orders[order_id]["amount"])

    def order_is_open(self, order_id: str, symbol: str) -> bool:
        order = self._orders.get(order_id)
        if order is None:
            cond = self._conditional_orders.get(order_id)
            return cond is not None and cond["algoStatus"] == "NEW"
        return order["status"] in {"open", "new", "partially_filled"}

    def order_is_filled(self, order_id: str, symbol: str) -> bool:
        order = self._orders.get(order_id)
        if order is None:
            cond = self._conditional_orders.get(order_id)
            return cond is not None and cond["algoStatus"] in {"FILLED", "CLOSED"}
        return order["status"] in {"closed", "filled"}
