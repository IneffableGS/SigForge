from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.client import (
    CoinglassClient,
    coinglass_symbol,
    parse_float,
    parse_latest_row,
)
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias


class CoinglassDerivativesSource:
    """Coinglass futures derivatives — liquidation + positioning (requires API key)."""

    source_id = "coinglass_derivatives"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, api_key: str = "", *, exchange: str = "Binance") -> None:
        self._client = CoinglassClient(api_key)
        self._exchange = exchange

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {
                "status": "fetch_failed",
                "reason": "missing_api_key",
                "source": self.source_id,
            }

        symbol = coinglass_symbol(query.symbol)
        params_base = {"symbol": symbol, "exchange": self._exchange}

        tasks = {
            "liquidation": self._client.get(
                "/api/futures/liquidation/aggregated-history",
                {**params_base, "interval": "1d", "limit": 1},
            ),
            "long_short": self._client.get(
                "/api/futures/global-long-short-account-ratio/history",
                {**params_base, "interval": "1h", "limit": 1},
            ),
            "top_ratio": self._client.get(
                "/api/futures/top-long-short-account-ratio/history",
                {**params_base, "interval": "1h", "limit": 1},
            ),
        }

        results: dict[str, object] = {}
        errors: list[str] = []
        for name, coro in tasks.items():
            try:
                results[name] = await coro
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}:{exc}")

        liq_row = parse_latest_row(results.get("liquidation"))
        ls_row = parse_latest_row(results.get("long_short"))
        top_row = parse_latest_row(results.get("top_ratio"))

        long_liq = None
        short_liq = None
        liq_total = None
        if liq_row:
            long_liq = parse_float(
                liq_row.get("longLiquidationUsd")
                or liq_row.get("long_liquidation_usd")
                or liq_row.get("longVolUsd"),
            )
            short_liq = parse_float(
                liq_row.get("shortLiquidationUsd")
                or liq_row.get("short_liquidation_usd")
                or liq_row.get("shortVolUsd"),
            )
            liq_total = parse_float(liq_row.get("liquidationUsd") or liq_row.get("totalLiquidationUsd"))
            if liq_total is None and long_liq is not None and short_liq is not None:
                liq_total = long_liq + short_liq

        long_short = parse_float(
            ls_row.get("longShortRatio") if ls_row else None,
        )
        top_ratio = parse_float(
            top_row.get("longShortRatio") if top_row else None,
        )

        if long_short is None and top_ratio is None and liq_total is None:
            return {
                "status": "fetch_failed",
                "source": self.source_id,
                "errors": errors,
            }

        heatmap = derive_liquidation_heatmap_bias(
            liquidation_long_usd=long_liq,
            liquidation_short_usd=short_liq,
            long_short_ratio=long_short or top_ratio,
        )

        return {
            "status": "partial" if errors else "available",
            "long_short_ratio": long_short,
            "top_trader_long_short_ratio": top_ratio,
            "taker_buy_sell_ratio": None,
            "liquidation_24h_usd": liq_total,
            "liquidation_long_usd": long_liq,
            "liquidation_short_usd": short_liq,
            "liquidation_heatmap_bias": heatmap,
            "source": self.source_id,
            "errors": errors or None,
        }
