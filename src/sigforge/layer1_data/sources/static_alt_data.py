from __future__ import annotations

import asyncio

from sigforge.layer1_data.models import DataKind, DataQuery


class StaticDerivativesSource:
    """Test / ``static_data`` hubs only — never register on mainnet diverse path."""

    source_id = "static_derivatives"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, payload: dict | None = None) -> None:
        self._payload = payload or {
            "status": "available",
            "long_short_ratio": 1.05,
            "top_trader_long_short_ratio": 0.98,
            "taker_buy_sell_ratio": 1.02,
            "liquidation_24h_usd": 12_500_000.0,
            "liquidation_long_usd": 7_000_000.0,
            "liquidation_short_usd": 5_500_000.0,
            "liquidation_heatmap_bias": "short_squeeze_risk",
            "etf_flow_24h_usd": 150_000_000.0,
            "source": "static_derivatives",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)


class StaticDefiSource:
    """Test / ``static_data`` hubs only."""

    source_id = "static_defi"
    data_kind = DataKind.DEFI

    def __init__(self, payload: dict | None = None) -> None:
        self._payload = payload or {
            "status": "available",
            "stablecoin_mcap_usd": 150_000_000_000.0,
            "stablecoin_change_7d_pct": 0.8,
            "stablecoin_change_24h_pct": 0.8 / 7.0,
            "chains": {
                "ethereum": {"tvl_usd": 50_000_000_000.0, "tvl_change_7d_pct": 1.2},
                "solana": {"tvl_usd": 8_000_000_000.0, "tvl_change_7d_pct": 2.5},
                "arbitrum": {"tvl_usd": 3_000_000_000.0, "tvl_change_7d_pct": -0.5},
            },
            "primary_chain": "ethereum",
            "source": "static_defi",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)
