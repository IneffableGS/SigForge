from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias
from sigforge.layer1_data.sources.symbols import binance_futures_symbol

FAPI_BASE = "https://fapi.binance.com"


async def _fetch_ratio_series(path: str, symbol: str, *, limit: int = 24) -> list[float]:
    url = f"{FAPI_BASE}/futures/data/{path}"
    params = {"symbol": symbol, "period": "1h", "limit": limit}
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    if not isinstance(rows, list) or not rows:
        return []
    ordered = sorted(
        (r for r in rows if isinstance(r, dict)),
        key=lambda r: int(r.get("timestamp", 0) or 0),
    )
    key = "buySellRatio" if path == "takerlongshortRatio" else "longShortRatio"
    out: list[float] = []
    for row in ordered:
        val = float(row.get(key, 0) or 0)
        if val > 0:
            out.append(val)
    return out


async def _fetch_ratio(path: str, symbol: str) -> float | None:
    series = await _fetch_ratio_series(path, symbol, limit=1)
    return series[-1] if series else None


def _series_latest_and_mean(series: list[float]) -> tuple[float | None, float | None]:
    if not series:
        return None, None
    return series[-1], round(sum(series) / len(series), 4)


class BinanceDerivativesSource:
    """Public Binance futures data ratios — no API key."""

    source_id = "binance_derivatives"
    data_kind = DataKind.DERIVATIVES

    async def fetch(self, query: DataQuery) -> dict:
        symbol = binance_futures_symbol(query.symbol)
        series_map: dict[str, list[float]] = {}
        errors: list[str] = []

        for path in (
            "globalLongShortAccountRatio",
            "topLongShortAccountRatio",
            "topLongShortPositionRatio",
            "takerlongshortRatio",
        ):
            try:
                series_map[path] = await _fetch_ratio_series(path, symbol, limit=24)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{path}:{exc}")
                series_map[path] = []

        long_short, long_short_24h = _series_latest_and_mean(series_map["globalLongShortAccountRatio"])
        top_ratio, top_ratio_24h = _series_latest_and_mean(series_map["topLongShortAccountRatio"])
        top_pos_ratio, top_pos_ratio_24h = _series_latest_and_mean(series_map["topLongShortPositionRatio"])
        taker_ratio, taker_ratio_24h = _series_latest_and_mean(series_map["takerlongshortRatio"])
        sample_hours = max((len(v) for v in series_map.values()), default=0)

        if long_short is None and top_ratio is None and top_pos_ratio is None and taker_ratio is None:
            return {
                "status": "fetch_failed",
                "source": self.source_id,
                "errors": errors,
            }

        heatmap = derive_liquidation_heatmap_bias(long_short_ratio=long_short or top_pos_ratio or top_ratio)
        if errors:
            status = "partial"
        elif heatmap is not None:
            status = "degraded"
        else:
            status = "available"
        return {
            "status": status,
            "long_short_ratio": long_short,
            "long_short_ratio_24h_mean": long_short_24h,
            "top_trader_long_short_ratio": top_ratio,
            "top_trader_long_short_ratio_24h_mean": top_ratio_24h,
            "top_trader_position_long_short_ratio": top_pos_ratio,
            "top_trader_position_long_short_ratio_24h_mean": top_pos_ratio_24h,
            "taker_buy_sell_ratio": taker_ratio,
            "taker_buy_sell_ratio_24h_mean": taker_ratio_24h,
            "period": "1h",
            "sample_hours": sample_hours,
            "liquidation_24h_usd": None,
            "liquidation_long_usd": None,
            "liquidation_short_usd": None,
            "liquidation_heatmap_bias": heatmap,
            "source": self.source_id,
        }
