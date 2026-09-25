"""Measurement-only Binance USDⓈ-M order client (Economic Sample #1).

One explicit, Human-Gate-authorized bounded measurement. This module exists
only so the sanctioned measurement plane can execute its ONE authorized real
round-trip without touching the Frozen Zone:

* it extends the HG12-A signed transport with the three endpoints the
  measurement needs (order placement/query, userTrades, exchangeInfo);
* every order it submits is a HEDGE-mode MARKET order bounded by the
  ``FuturesMeasurementRuntime`` venue filters and BM-AUTH-2 scope checks;
* it carries no strategy, no scheduling, no retry-the-order loop: a failed
  submission raises and the caller stops (gate failure policy);
* ``REAL_MEASUREMENT_AUTHORIZED`` stays owned by the caller, which may only
  construct this client under the recorded Human Gate.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from typing import Any, Mapping

from sigforge.application.binance_funding_income import (
    BinanceCredentials,
    BinanceIncomeError,
    BinanceReadOnlyIncomeClient,
    _classify_http,
    _hex_signature,
)
from sigforge.contracts.futures_measurement import VenueFilter

ORDER_PATH = "/fapi/v1/order"
USER_TRADES_PATH = "/fapi/v1/userTrades"
EXCHANGE_INFO_PATH = "/fapi/v1/exchangeInfo"
TICKER_PRICE_PATH = "/fapi/v1/ticker/price"


class FuturesOrderClientError(BinanceIncomeError):
    """Typed order-path failure; the caller stops, never retries the order."""


class BinanceFuturesMeasurementOrderClient(BinanceReadOnlyIncomeClient):
    """Signed measurement order path over the existing HG12-A transport."""

    _measurement_endpoints = (ORDER_PATH, USER_TRADES_PATH)
    #: Signed GET queries the measurement needs (order status, fills). The
    #: order CHANGING path stays separately guarded behind ``_signed_post``.
    _read_only_endpoints = BinanceReadOnlyIncomeClient._read_only_endpoints + (
        ORDER_PATH,
        USER_TRADES_PATH,
    )

    def _signed_post(self, path: str, params: Mapping[str, Any]) -> Any:
        if path not in self._measurement_endpoints:
            raise FuturesOrderClientError(
                "FORBIDDEN_ENDPOINT", f"{path} is not a measurement endpoint"
            )
        if self._credentials is None:
            raise FuturesOrderClientError("AUTH", "credentials not configured")
        ordered = {key: params[key] for key in sorted(params) if params[key] is not None}
        ordered["recvWindow"] = self._recv_window_ms
        ordered["timestamp"] = int(self._clock_ms())
        query = urllib.parse.urlencode(ordered)
        signature = _hex_signature(self._credentials.api_secret, query)
        url = f"{self._base_url}{path}?{query}&signature={signature}"
        headers = {
            "X-MBX-APIKEY": self._credentials.api_key,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        # Bounded attempts only: transport retries are capped, an order
        # rejection never loops (gate failure policy).
        for attempt in range(1, self._max_retries + 2):
            try:
                request = urllib.request.Request(url, headers=dict(headers), method="POST")
                with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                    status, body = int(response.status), response.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as exc:
                status, body = int(exc.code), exc.read().decode("utf-8", "replace")
            except Exception as exc:  # noqa: BLE001
                if attempt <= self._max_retries:
                    self._sleep(self._backoff_s * attempt)
                    continue
                raise FuturesOrderClientError("NETWORK", type(exc).__name__) from exc
            if status == 200:
                try:
                    return json.loads(body)
                except json.JSONDecodeError as exc:
                    raise FuturesOrderClientError("MALFORMED", "non-json body") from exc
            kind, retryable = _classify_http(status, body)
            # A transport-level rate limit may be retried; a venue rejection of
            # the order itself must surface immediately (no silent re-submit).
            if retryable and attempt <= self._max_retries:
                self._sleep(self._backoff_s * attempt)
                continue
            raise FuturesOrderClientError(
                kind, f"http {status}: {body[:200]}", http_status=status, retryable=retryable
            )

    def submit_market_hedge_order(
        self,
        *,
        symbol: str,
        side: str,
        position_side: str,
        quantity: Decimal,
        client_order_id: str,
    ) -> dict[str, Any]:
        """One MARKET HEDGE order; newClientOrderId makes it replay-auditable."""
        payload = self._signed_post(
            ORDER_PATH,
            {
                "symbol": str(symbol).upper().replace("/", ""),
                "side": str(side).upper(),
                "positionSide": str(position_side).upper(),
                "type": "MARKET",
                "quantity": _plain(quantity),
                "newClientOrderId": str(client_order_id),
            },
        )
        if not isinstance(payload, dict) or not payload.get("orderId"):
            raise FuturesOrderClientError("MALFORMED", "order ack is not an object")
        return payload

    def fetch_order(self, *, symbol: str, orig_client_order_id: str) -> dict[str, Any]:
        payload = self._signed_get(
            ORDER_PATH,
            {
                "symbol": str(symbol).upper().replace("/", ""),
                "origClientOrderId": str(orig_client_order_id),
            },
        )
        if not isinstance(payload, dict) or not payload.get("orderId"):
            raise FuturesOrderClientError("MALFORMED", "order query is not an object")
        return payload

    def fetch_user_trades(self, *, symbol: str, order_id: int) -> list[dict[str, Any]]:
        return self.fetch_recent_user_trades(symbol, order_id=order_id)

    def fetch_recent_user_trades(
        self, symbol: str, *, order_id: int | None = None, limit: int = 1
    ) -> list[dict[str, Any]]:
        """Read venue execution rows (optionally for one order).

        ``order_id=None`` returns the most recent rows for the symbol: used by the
        pre-order projection-schema probe (no order is placed by this call).
        """
        wanted = str(symbol).upper().replace("/", "")
        params: dict[str, Any] = {"symbol": wanted}
        if order_id is not None:
            params["orderId"] = int(order_id)
        else:
            params["limit"] = int(limit)
        payload = self._signed_get(USER_TRADES_PATH, params)
        if not isinstance(payload, list) or any(
            not isinstance(row, dict) for row in payload
        ):
            raise FuturesOrderClientError("MALFORMED", "userTrades payload invalid")
        return list(payload)

    def fetch_venue_filter(self, symbol: str) -> VenueFilter:
        """Read the live venue filter for one symbol (public, unsigned)."""
        wanted = str(symbol).upper().replace("/", "")
        url = f"{self._base_url}{EXCHANGE_INFO_PATH}?symbol={wanted}"
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        row = next(
            (
                item
                for item in payload.get("symbols", [])
                if isinstance(item, dict) and item.get("symbol") == wanted
            ),
            None,
        )
        if row is None:
            raise FuturesOrderClientError("MALFORMED", f"{wanted} missing from exchangeInfo")
        if row.get("contractType") != "PERPETUAL" or row.get("quoteAsset") != "USDT":
            raise FuturesOrderClientError("SCOPE", f"{wanted} is not a USDT-M perpetual")
        filters = {
            item.get("filterType"): item
            for item in row.get("filters", [])
            if isinstance(item, dict)
        }
        lot = filters.get("LOT_SIZE") or {}
        notional = filters.get("MIN_NOTIONAL") or {}
        return VenueFilter(
            symbol=wanted,
            min_notional=Decimal(str(notional.get("notional") or "0")),
            min_qty=Decimal(str(lot.get("minQty") or "0")),
            qty_step=Decimal(str(lot.get("stepSize") or "0")),
            status=str(row.get("status") or ""),
        )

    def fetch_reference_price(self, symbol: str) -> Decimal:
        """Latest last price (public, unsigned) used only for bounded sizing."""
        wanted = str(symbol).upper().replace("/", "")
        url = f"{self._base_url}{TICKER_PRICE_PATH}?symbol={wanted}"
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        price = payload.get("price") if isinstance(payload, dict) else None
        if not price:
            raise FuturesOrderClientError("MALFORMED", "reference price missing")
        return Decimal(str(price))

    def submit_entry(self, payload: Mapping[str, Any]) -> Any:
        """The runtime's FuturesExchangeClient seam (gate-checked upstream)."""
        return self.submit_market_hedge_order(
            symbol=str(payload["symbol"]),
            side=str(payload["side"]),
            position_side=str(payload["position_side"]),
            quantity=Decimal(str(payload["quantity"])),
            client_order_id=str(payload["client_order_id"]),
        )


def _plain(value: Decimal) -> str:
    return format(value, "f")
