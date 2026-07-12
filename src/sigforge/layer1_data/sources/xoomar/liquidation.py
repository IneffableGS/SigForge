from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.liquidation.schema import build_liquidation_payload
from sigforge.layer1_data.sources.xoomar.client import XoomarClient, parse_float


class XoomarMarketLiquidationSource:
    """Xoomar Pulse — market-wide 24h liquidation regime (cross-exchange, not per-symbol)."""

    source_id = "xoomar_market_liquidation"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, *, enabled: bool = True) -> None:
        self._client = XoomarClient()
        self._enabled = enabled

    async def fetch(self, query: DataQuery) -> dict:
        del query  # market-wide context; symbol param on Xoomar API is currently ignored
        if not self._enabled:
            return {
                "status": "fetch_failed",
                "reason": "disabled",
                "source": self.source_id,
            }

        try:
            data = await self._client.get_market_liquidations()
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "fetch_failed",
                "source": self.source_id,
                "errors": [str(exc)],
            }

        long_usd = parse_float(data.get("longUsd"))
        short_usd = parse_float(data.get("shortUsd"))
        total_usd = parse_float(data.get("totalUsd"))
        if total_usd is None and long_usd is not None and short_usd is not None:
            total_usd = long_usd + short_usd

        if total_usd is None or total_usd <= 0:
            return {
                "status": "degraded",
                "reason": "quiet_market_or_zero_window",
                "source": self.source_id,
                "scope": "market_wide",
            }

        payload = build_liquidation_payload(
            source=self.source_id,
            long_usd=long_usd,
            short_usd=short_usd,
            total_usd=total_usd,
            status="available",
            extra={
                "scope": "market_wide",
                "max_single_usd": parse_float(data.get("maxSingleUsd")),
                "period": data.get("period"),
            },
        )
        payload["per_symbol"] = False
        return payload
