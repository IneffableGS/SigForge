from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

_CLIENT_ORDER_ID_MAX = 36
_SAFE_CLIENT_ORDER_ID = re.compile(r"[^a-zA-Z0-9_-]")
# A legitimate idempotent retry reuses the same clientOrderId within seconds;
# anything older is a historical-order collision and must fail closed.
_IDEMPOTENCY_RECENCY_SEC = 300


class IdempotencyCollisionError(RuntimeError):
    """An idempotency query matched an order that is not the current execution.

    Raised by the adapter instead of silently returning a historical order, so
    a reused clientOrderId can never pollute the close path (G6 root cause).
    """


class VenuePositionFetchError(RuntimeError):
    """Futures position could not be read from the venue (fail-closed for Recovery)."""


def _position_symbol_matches(requested: str, venue_symbol: str) -> bool:
    """Match OMS symbol (e.g. BTC/USDT) to ccxt futures symbol (e.g. BTC/USDT:USDT)."""
    if not venue_symbol:
        return False
    if requested == venue_symbol:
        return True
    if venue_symbol.startswith(f"{requested}:"):
        return True
    req_compact = requested.replace("/", "")
    ven_base = venue_symbol.split(":", 1)[0].replace("/", "")
    return req_compact == ven_base


def _signed_position_size_from_record(pos: dict) -> Decimal:
    info = pos.get("info") or {}
    raw_amt = info.get("positionAmt")
    if raw_amt is not None:
        return Decimal(str(raw_amt))
    contracts = pos.get("contracts")
    if contracts is None:
        contracts = pos.get("positionAmt") or pos.get("amount") or 0
    size = Decimal(str(contracts or 0))
    if size == 0:
        return Decimal("0")
    side = str(pos.get("side") or "").lower()
    if side == "short":
        return -abs(size)
    if side == "long":
        return abs(size)
    return size


def stable_client_order_id(business_key: str) -> str:
    """Deterministic Binance-safe clientOrderId from a business key (intent/command)."""
    cleaned = _SAFE_CLIENT_ORDER_ID.sub("", business_key or "")
    if 1 <= len(cleaned) <= _CLIENT_ORDER_ID_MAX:
        return cleaned
    return hashlib.sha256((business_key or "").encode("utf-8")).hexdigest()[
        :_CLIENT_ORDER_ID_MAX
    ]


def validate_idempotent_order_match(
    *,
    requested_symbol: str,
    requested_side: str,
    requested_reduce_only: bool,
    existing: dict | None,
    hedge_mode: bool = False,
    requested_position_side: str | None = None,
) -> None:
    """Fail-closed check that an idempotency hit is the CURRENT execution.

    The query already matched the requested clientOrderId, so the run marker is
    implied by clientOrderId equality. We additionally require symbol, side and
    reduceOnly to match AND the order to be recent; a stale (historical)
    reused clientOrderId raises ``IdempotencyCollisionError``.
    """

    if existing is None:
        raise IdempotencyCollisionError("idempotency hit missing order record")
    ex_symbol = str(existing.get("symbol") or "")
    if not _position_symbol_matches(requested_symbol, ex_symbol):
        raise IdempotencyCollisionError(
            f"idempotency symbol mismatch: requested={requested_symbol} existing={ex_symbol}"
        )
    ex_side = str(existing.get("side") or "").lower()
    if ex_side != str(requested_side).lower():
        raise IdempotencyCollisionError(
            f"idempotency side mismatch: requested={requested_side} existing={ex_side}"
        )
    if hedge_mode:
        # Binance Hedge (dual) mode rejects reduceOnly, so the idempotency
        # identity is carried by positionSide instead.
        ex_pos = str((existing.get("info") or {}).get("positionSide") or "").upper()
        req_pos = str(requested_position_side or "").upper()
        if not ex_pos or not req_pos or ex_pos != req_pos:
            raise IdempotencyCollisionError(
                f"idempotency positionSide mismatch: requested={req_pos} "
                f"existing={ex_pos}"
            )
    else:
        ex_reduce = bool(existing.get("reduceOnly") or existing.get("reduce_only"))
        if ex_reduce != bool(requested_reduce_only):
            raise IdempotencyCollisionError(
                f"idempotency reduceOnly mismatch: requested={requested_reduce_only} "
                f"existing={ex_reduce}"
            )
    ts = existing.get("timestamp")
    if ts is None:
        raise IdempotencyCollisionError(
            "idempotency hit has no timestamp (cannot prove recency)"
        )
    ts_sec = float(ts) / 1000.0 if float(ts) > 1e12 else float(ts)
    age = time.time() - ts_sec
    if age > _IDEMPOTENCY_RECENCY_SEC:
        raise IdempotencyCollisionError(
            f"idempotency hit is stale (age={age:.0f}s > "
            f"{_IDEMPOTENCY_RECENCY_SEC}s); refusing historical order reuse"
        )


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
        environment: Any = None,
    ) -> None:
        self._market_type = market_type
        self._exchange_id = exchange_id
        self.adapter_idempotency_v0 = bool(adapter_idempotency_v0)
        self._environment = environment
        self.hedge_mode = False
        self._market_cache: dict[str, dict] = {}
        self._exchange = client if client is not None else self._build(api_key, api_secret, testnet)

    def _build(self, api_key: str, api_secret: str, testnet: bool):
        from sigforge.core.exchange.ccxt_factory import create_execution_exchange

        return create_execution_exchange(
            exchange_id=self._exchange_id,
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
            market_type=self._market_type,  # type: ignore[arg-type]
            environment=self._environment,
        )

    @property
    def raw(self) -> Any:
        return self._exchange

    def set_hedge_mode(self, enabled: bool) -> None:
        """Declare the venue position mode (Hedge dualSidePosition=true)."""
        self.hedge_mode = bool(enabled)

    def fetch_position_mode(self) -> bool:
        """Read-only position-mode probe (GET /fapi/v1/positionSide/dual)."""
        method = getattr(
            self._exchange,
            "fapiprivate_get_positionside_dual",
            None,
        ) or getattr(self._exchange, "fapiPrivateGetPositionSideDual")
        resp = method()
        return bool(resp.get("dualSidePosition"))

    def market_filters(self, symbol: str) -> dict[str, Any]:
        """Runtime LOT_SIZE / MARKET_LOT_SIZE / MIN_NOTIONAL for a symbol."""
        if symbol not in self._market_cache:
            market = self._market(symbol)
            info = market.get("info") or {}
            filters = {f.get("filterType"): f for f in (info.get("filters") or [])}
            lot = filters.get("MARKET_LOT_SIZE") or filters.get("LOT_SIZE") or {}
            mn = filters.get("MIN_NOTIONAL") or {}
            self._market_cache[symbol] = {
                "min_qty": lot.get("minQty"),
                "step_size": lot.get("stepSize"),
                "min_notional": mn.get("notional"),
                "market_symbol": market.get("symbol"),
            }
        return dict(self._market_cache[symbol])

    def _market(self, symbol: str) -> dict:
        try:
            return self._exchange.market(symbol)
        except Exception:
            return self._exchange.market(f"{symbol}:USDT")

    def _hedge_position_side(
        self,
        side: str,
        *,
        reduce_only: bool = False,
        position_side: str | None = None,
    ) -> str | None:
        """Resolve Hedge-mode positionSide (None in one-way mode)."""
        if not self.hedge_mode:
            return None
        if position_side:
            return str(position_side).upper()
        side_l = str(side).lower()
        if reduce_only:
            # Reduce orders close the opposite position side.
            return "SHORT" if side_l == "buy" else "LONG"
        return "LONG" if side_l == "buy" else "SHORT"

    def fetch_balance_usdt(self) -> Decimal:
        balance = self._exchange.fetch_balance()
        free = balance.get("free", {}).get("USDT", 0)
        return Decimal(str(free))

    def fetch_total_balance_usdt(self) -> Decimal:
        """Wallet/collateral total USDT (ccxt balance["total"]); distinct from free."""
        balance = self._exchange.fetch_balance()
        total = balance.get("total", {}).get("USDT", 0)
        return Decimal(str(total))

    def fetch_ticker_price(self, symbol: str) -> Decimal:
        ticker = self._exchange.fetch_ticker(symbol)
        return Decimal(str(ticker["last"]))

    def fetch_position_size(self, symbol: str) -> Decimal:
        """Signed net USDT-M futures position (long+, short-, flat=0).

        Reads venue futures positions only. Wallet/collateral balances are ignored.
        Raises VenuePositionFetchError when the futures position API is unavailable.
        """
        if not hasattr(self._exchange, "fetch_positions"):
            raise VenuePositionFetchError(
                f"futures position API unavailable for {symbol}: "
                "exchange has no fetch_positions"
            )
        try:
            try:
                positions = self._exchange.fetch_positions([symbol])
            except TypeError:
                positions = self._exchange.fetch_positions()
        except Exception as exc:
            raise VenuePositionFetchError(
                f"futures position fetch failed for {symbol}: {exc}"
            ) from exc

        for pos in positions or []:
            if not _position_symbol_matches(symbol, str(pos.get("symbol") or "")):
                continue
            return _signed_position_size_from_record(pos)
        return Decimal("0")

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return Decimal(str(self._exchange.amount_to_precision(symbol, float(amount))))

    def amount_to_precision_ceil(self, symbol: str, amount: Decimal) -> Decimal:
        """Round UP to the venue step (amount precision).

        ccxt's amount_to_precision truncates; for fixed-notional pilot orders
        truncation can drop the notional below Binance's minNotional (e.g.
        5.6/94.06 = 0.05954 -> 0.05 -> 4.70 < 5). Ceil keeps the smallest step
        at or above the requested notional (0.06 -> 5.64 >= 5).
        """
        from decimal import ROUND_CEILING

        try:
            market = self._market(symbol)
            step = Decimal(str(market.get("precision", {}).get("amount") or 0))
        except Exception:  # noqa: BLE001 - fall back to truncation
            return self.amount_to_precision(symbol, amount)
        if step <= 0:
            return self.amount_to_precision(symbol, amount)
        value = Decimal(str(amount))
        return (value / step).to_integral_value(rounding=ROUND_CEILING) * step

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
        *,
        reduce_only: bool = False,
        position_side: str | None = None,
    ) -> dict:
        cid = client_order_id
        pos_side = self._hedge_position_side(
            side, reduce_only=reduce_only, position_side=position_side
        )
        if cid and self.adapter_idempotency_v0:
            cid = stable_client_order_id(cid)
            existing = self.query_order(symbol, client_order_id=cid)
            if existing is not None:
                validate_idempotent_order_match(
                    requested_symbol=symbol,
                    requested_side=side,
                    requested_reduce_only=reduce_only,
                    existing=existing,
                    hedge_mode=self.hedge_mode,
                    requested_position_side=pos_side,
                )
                return existing

        params: dict = {}
        if cid:
            params["newClientOrderId"] = cid
        if self.hedge_mode:
            # Binance Hedge (dual) mode rejects reduceOnly; positionSide is the
            # mandatory side selector instead.
            if pos_side:
                params["positionSide"] = pos_side
        elif reduce_only:
            params["reduceOnly"] = True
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
        # Binance USDT-M futures: limit-based STOP_LOSS_LIMIT is not a valid
        # order type for these markets; use the market-stop form (ccxt maps
        # type=market + stopLossPrice to STOP_MARKET).
        params = {"stopLossPrice": float(stop_price)}
        pos_side = self._hedge_position_side(side, reduce_only=True)
        if pos_side:
            params["positionSide"] = pos_side
        else:
            # One-way mode: the protection order reduces the existing position
            # and must be reduce-only (Binance USDT-M close semantics).
            params["reduceOnly"] = True
        return self._exchange.create_order(
            symbol, "market", side, float(amount), None, params
        )

    def create_take_profit(
        self,
        symbol: str,
        side: str,
        amount: Decimal,
        stop_price: Decimal,
        limit_price: Decimal | None = None,
    ) -> dict:
        # Binance USDT-M futures market-take-profit (ccxt type=market +
        # takeProfitPrice -> TAKE_PROFIT_MARKET).
        params = {"takeProfitPrice": float(stop_price)}
        pos_side = self._hedge_position_side(side, reduce_only=True)
        if pos_side:
            params["positionSide"] = pos_side
        else:
            # One-way mode: reduce-only close semantics (see create_stop_loss).
            params["reduceOnly"] = True
        return self._exchange.create_order(
            symbol, "market", side, float(amount), None, params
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

    def _binance_symbol(self, symbol: str) -> str:
        """Convert an OMS symbol (SOL/USDT) to the Binance raw symbol (SOLUSDT)."""
        market = self._market(symbol)
        raw = market.get("symbol") or market.get("id") or symbol
        return str(raw).split(":")[0].replace("/", "").upper()

    def _conditional_method(self, camel: str, snake: str):
        """Resolve the ccxt algo/conditional endpoint method (either naming)."""
        for name in (camel, snake):
            method = getattr(self._exchange, name, None)
            if method is not None:
                return method
        raise RuntimeError(f"conditional endpoint unavailable: {camel}")

    def fetch_open_conditional_orders(self, symbol: str) -> list[dict]:
        """List open conditional/algo orders (STOP_MARKET / TAKE_PROFIT_MARKET).

        Binance USDT-M conditional orders live in the /fapi/v1/algo namespace,
        NOT the regular order namespace; fetch_order/fetch_open_orders cannot
        see them (regular query returns -2013).
        """
        method = self._conditional_method(
            "fapiPrivateGetOpenAlgoOrders", "fapiprivateGetOpenalgoorders"
        )
        return list(method({"symbol": self._binance_symbol(symbol)}) or [])

    def cancel_conditional_order(self, symbol: str, algo_id) -> dict:
        """Cancel a conditional/algo order by its algoId."""
        method = self._conditional_method(
            "fapiPrivateDeleteAlgoOrder", "fapiprivateDeleteAlgoorder"
        )
        raw_algo_id = (
            int(algo_id) if str(algo_id).isdigit() else str(algo_id)
        )
        return method(
            {
                "symbol": self._binance_symbol(symbol),
                "algoId": raw_algo_id,
            }
        )

    def fetch_order(self, order_id: str, symbol: str) -> dict:
        return self._exchange.fetch_order(order_id, symbol)

    def resolve_fill(
        self, symbol: str, order_id: str
    ) -> tuple[Decimal | None, Decimal | None]:
        """Resolve the venue's final executed average price and fee for an order.

        The create-order response for a market order may not yet contain the
        final average/price, so OMS must not fall back to a pre-trade quote.
        ``fetch_order`` provides the volume-weighted average; ``fetch_my_trades``
        provides per-trade fills + fees (correct for partial fills). Returns
        ``(average_price, fee_usdt)`` where either may be ``None`` when the
        venue truth cannot be resolved (never fabricated as 0).
        """
        average: Decimal | None = None
        fee: Decimal | None = None
        try:
            order = self._exchange.fetch_order(order_id, symbol)
            raw_avg = order.get("average") or order.get("price")
            if raw_avg is not None:
                p = Decimal(str(raw_avg))
                if p > 0:
                    average = p
            f = order.get("fee")
            if isinstance(f, dict) and f.get("cost"):
                fee = self._fee_cost_in_usdt(f, average)
        except Exception:  # noqa: BLE001 - caller treats as unresolved
            pass
        if fee is None:
            try:
                trades = self._exchange.fetch_my_trades(symbol, limit=100)
                total = Decimal("0")
                found = False
                for t in trades or []:
                    if str(t.get("order")) == str(order_id):
                        tf = t.get("fee") or {}
                        if isinstance(tf, dict) and tf.get("cost"):
                            found = True
                            total += self._fee_cost_in_usdt(tf, t.get("price"))
                if found:
                    fee = total
            except Exception:  # noqa: BLE001
                pass
        return average, fee

    def resolve_execution_provenance(
        self, symbol: str, order_id: str
    ) -> dict[str, Any]:
        """Resolve venue execution provenance for one order (HG12-C S1).

        Returns additive execution truth only; nothing is fabricated:

        * ``venue_trade_id`` - the venue trade id when exactly ONE trade matches
          the order (several matching trades are ambiguous, so the value stays
          ``None`` instead of inventing a composite id);
        * ``venue_filled_at`` - the venue's last-fill timestamp as canonical UTC
          ISO-8601 (``None`` when the venue exposes none);
        * ``fee_usdt`` / ``fee_source`` - the venue fee and its provenance
          (``EXECUTION_TRUTH`` when resolved, ``UNKNOWN`` otherwise). The fee is
          never defaulted to zero.

        The ccxt calls are the same ones ``resolve_fill`` already performs, so
        the seam adds no unbounded polling.
        """
        provenance: dict[str, Any] = {
            "venue_trade_id": None,
            "venue_filled_at": None,
            "fee_usdt": None,
            "fee_source": "UNKNOWN",
        }
        order: dict[str, Any] | None = None
        try:
            order = self._exchange.fetch_order(order_id, symbol)
        except Exception:  # noqa: BLE001 - unresolved venue truth stays UNKNOWN
            order = None

        trades: list[dict[str, Any]] = []
        try:
            for trade in self._exchange.fetch_my_trades(symbol, limit=100) or []:
                if str(trade.get("order")) == str(order_id):
                    trades.append(trade)
        except Exception:  # noqa: BLE001 - trades unavailable -> no trade id
            trades = []

        if len(trades) == 1:
            trade_id = trades[0].get("id")
            if trade_id not in (None, ""):
                provenance["venue_trade_id"] = str(trade_id)

        venue_ms: int | None = None
        if trades:
            stamps = [
                int(trade["timestamp"])
                for trade in trades
                if isinstance(trade.get("timestamp"), (int, float))
            ]
            if stamps:
                venue_ms = max(stamps)
        if venue_ms is None and order is not None:
            for key in ("lastTradeTimestamp", "timestamp"):
                value = order.get(key)
                if isinstance(value, (int, float)) and value > 0:
                    venue_ms = int(value)
                    break
        if venue_ms is not None and venue_ms > 0:
            provenance["venue_filled_at"] = (
                datetime.fromtimestamp(venue_ms / 1000.0, tz=timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%S.%f")
                + "Z"
            )

        fee: Decimal | None = None
        if order is not None:
            order_fee = order.get("fee")
            if isinstance(order_fee, dict) and order_fee.get("cost"):
                avg = order.get("average") or order.get("price")
                fee = self._fee_cost_in_usdt(order_fee, avg)
        if fee is None and trades:
            total = Decimal("0")
            found = False
            for trade in trades:
                trade_fee = trade.get("fee") or {}
                if isinstance(trade_fee, dict) and trade_fee.get("cost"):
                    found = True
                    total += self._fee_cost_in_usdt(trade_fee, trade.get("price"))
            if found:
                fee = total
        if fee is not None:
            provenance["fee_usdt"] = fee
            provenance["fee_source"] = "EXECUTION_TRUTH"
        return provenance

    @staticmethod
    def _fee_cost_in_usdt(fee: dict, price) -> Decimal:
        """Return fee.cost in USDT; convert base-asset fee using fill price."""
        cost = Decimal(str(fee.get("cost") or "0"))
        currency = str(fee.get("currency") or "USDT").upper()
        if currency in {"USDT", "USDC", "BUSD"}:
            return cost
        # Base-asset fee: approximate USDT value at the fill price.
        if price is not None:
            try:
                p = Decimal(str(price))
                if p > 0:
                    return cost * p
            except Exception:  # noqa: BLE001
                pass
        return cost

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
