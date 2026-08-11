from __future__ import annotations

import asyncio

from sigforge.layer1_data.models import DataKind, DataQuery


class StaticMacroSource:
    source_id = "static_macro"
    data_kind = DataKind.MACRO

    def __init__(self, payload: dict | None = None) -> None:
        self._payload = payload or {
            "status": "available",
            "total_market_cap_usd": 2_500_000_000_000.0,
            "market_cap_change_24h_pct": 0.5,
            "usd_strength_proxy": 0.92,
            "dxy_index": 104.5,
            "treasury_10y_yield_pct": 4.25,
            "source": "static",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)
