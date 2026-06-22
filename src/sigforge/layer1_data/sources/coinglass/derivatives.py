from __future__ import annotations

import asyncio

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.client import CoinglassClient, coinglass_symbol


def _latest_ratio(rows: object, key: str = "longShortRatio") -> float | None:
    if not isinstance(rows, list) or not rows:
        return None
    last = rows[-1]
    if isinstance(last, dict):
        val = last.get(key) or last.get("longAccount") or last.get("ratio")
        if val is not None:
            return float(val)
    return None


def _heatmap_bias(raw: object) -> str | None:
    """Thin summary: which side has more liquidation notional in heatmap payload."""
    if not isinstance(raw, dict):
        return None
    long_usd = float(raw.get("longLiquidationUsd", raw.get("longUsd", 0)) or 0)
    short_usd = float(raw.get("shortLiquidationUsd", raw.get("shortUsd", 0)) or 0)
    if isinstance(raw.get("data"), list):
        long_usd = short_usd = 0.0
        for row in raw["data"]:
            if not isinstance(row, dict):
                continue
            long_usd += float(row.get("longLiquidationUsd", row.get("long", 0)) or 0)
            short_usd += float(row.get("shortLiquidationUsd", row.get("short", 0)) or 0)
    if long_usd == 0 and short_usd == 0:
        return None
    if long_usd > short_usd * 1.2:
        return "long_cascade_risk"
    if short_usd > long_usd * 1.2:
        return "short_squeeze_risk"
    return "balanced"


def _etf_flow_24h(raw: object) -> float | None:
    if not isinstance(raw, list) or not raw:
        return None
    total = 0.0
    for row in raw[-1:]:
        if isinstance(row, dict):
            total += float(row.get("flowUsd", row.get("netFlow", row.get("value", 0))) or 0)
    return total if total != 0 else None


def _sum_liquidations(rows: object) -> tuple[float | None, float | None, float | None]:
    if not isinstance(rows, list) or not rows:
        return None, None, None
    long_usd = 0.0
    short_usd = 0.0
    for row in rows[-24:]:
        if not isinstance(row, dict):
            continue
        long_usd += float(row.get("longLiquidationUsd", row.get("longVolUsd", 0)) or 0)
        short_usd += float(row.get("shortLiquidationUsd", row.get("shortVolUsd", 0)) or 0)
    total = long_usd + short_usd
    if total <= 0:
        return None, None, None
    return total, long_usd, short_usd


class CoinglassDerivativesSource:
    source_id = "coinglass_derivatives"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, api_key: str) -> None:
        self._client = CoinglassClient(api_key)

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {"status": "fetch_failed", "reason": "missing_api_key", "source": self.source_id}

        coin = coinglass_symbol(query.symbol)
        long_short = None
        top_ratio = None
        taker_ratio = None
        liq_total = liq_long = liq_short = None
        heatmap_bias = None
        etf_flow_24h = None

        try:
            ls_raw = await self._client.get(
                "/api/futures/global-long-short-account-ratio/history",
                {"symbol": coin, "interval": "1h", "limit": 1},
            )
            long_short = _latest_ratio(ls_raw)
        except Exception:
            pass

        try:
            top_raw = await self._client.get(
                "/api/futures/top-long-short-account-ratio/history",
                {"symbol": coin, "interval": "1h", "limit": 1},
            )
            top_ratio = _latest_ratio(top_raw)
        except Exception:
            pass

        try:
            taker_raw = await self._client.get(
                "/api/futures/taker-buy-sell-volume/exchange-list",
                {"symbol": coin, "range": "4h"},
            )
            if isinstance(taker_raw, list) and taker_raw:
                buy = sum(float(r.get("buyVolUsd", 0) or 0) for r in taker_raw if isinstance(r, dict))
                sell = sum(float(r.get("sellVolUsd", 0) or 0) for r in taker_raw if isinstance(r, dict))
                if sell > 0:
                    taker_ratio = buy / sell
        except Exception:
            pass

        try:
            liq_raw = await self._client.get(
                "/api/futures/liquidation/aggregated-history",
                {"symbol": coin, "interval": "1h", "limit": 24},
            )
            liq_total, liq_long, liq_short = _sum_liquidations(liq_raw)
        except Exception:
            pass

        try:
            heatmap_raw = await self._client.get(
                "/api/futures/liquidation/aggregated-heatmap/model1",
                {"symbol": coin, "interval": "1h"},
            )
            heatmap_bias = _heatmap_bias(heatmap_raw)
        except Exception:
            pass

        if coin == "BTC":
            try:
                etf_raw = await self._client.get("/api/bitcoin/etf/flow-history", {"limit": 1})
                etf_flow_24h = _etf_flow_24h(etf_raw)
            except Exception:
                pass

        if all(
            v is None
            for v in (long_short, top_ratio, taker_ratio, liq_total, heatmap_bias, etf_flow_24h)
        ):
            return {"status": "fetch_failed", "source": self.source_id}

        await asyncio.sleep(0)
        return {
            "status": "available",
            "long_short_ratio": long_short,
            "top_trader_long_short_ratio": top_ratio,
            "taker_buy_sell_ratio": taker_ratio,
            "liquidation_24h_usd": liq_total,
            "liquidation_long_usd": liq_long,
            "liquidation_short_usd": liq_short,
            "liquidation_heatmap_bias": heatmap_bias,
            "etf_flow_24h_usd": etf_flow_24h,
            "source": self.source_id,
        }
