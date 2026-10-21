from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias
from sigforge.layer1_data.sources.symbols import binance_futures_symbol

FAPI_BASE = "https://fapi.binance.com"


async def _fetch_ratio(path: str, symbol: str) -> float | None:
    url = f"{FAPI_BASE}/futures/data/{path}"
    params = {"symbol": symbol, "period": "1h", "limit": 1}
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    if not rows:
        return None
    row = rows[0]
    if path == "takerlongshortRatio":
        return float(row.get("buySellRatio", 0) or 0) or None
    return float(row.get("longShortRatio", 0) or 0) or None


class BinanceDerivativesSource:
    """Public Binance futures data ratios — no API key."""

    source_id = "binance_derivatives"
    data_kind = DataKind.DERIVATIVES

    async def fetch(self, query: DataQuery) -> dict:
        symbol = binance_futures_symbol(query.symbol)
        long_short = None
        top_ratio = None
        taker_ratio = None
        errors: list[str] = []

        for path in (
            "globalLongShortAccountRatio",
            "topLongShortAccountRatio",
            "takerlongshortRatio",
        ):
            try:
                val = await _fetch_ratio(path, symbol)
                if path == "globalLongShortAccountRatio":
                    long_short = val
                elif path == "topLongShortAccountRatio":
                    top_ratio = val
                else:
                    taker_ratio = val
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{path}:{exc}")

        if long_short is None and top_ratio is None and taker_ratio is None:
            return {
                "status": "fetch_failed",
                "source": self.source_id,
                "errors": errors,
            }

        heatmap = derive_liquidation_heatmap_bias(long_short_ratio=long_short or top_ratio)
        if errors:
            status = "partial"
        elif heatmap is not None:
            status = "degraded"
        else:
            status = "available"
        return {
            "status": status,
            "long_short_ratio": long_short,
            "top_trader_long_short_ratio": top_ratio,
            "taker_buy_sell_ratio": taker_ratio,
            "liquidation_24h_usd": None,
            "liquidation_long_usd": None,
            "liquidation_short_usd": None,
            "liquidation_heatmap_bias": heatmap,
            "source": self.source_id,
        }
