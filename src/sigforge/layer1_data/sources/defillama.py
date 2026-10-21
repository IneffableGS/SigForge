from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery

STABLECOINS_URL = "https://stablecoins.llama.fi/stablecoins"
CHAINS_URL = "https://api.llama.fi/v2/chains"

CHAIN_NAME_MAP: dict[str, str] = {
    "ethereum": "Ethereum",
    "solana": "Solana",
    "arbitrum": "Arbitrum",
    "bsc": "BSC",
    "polygon": "Polygon",
}

SYMBOL_PRIMARY_CHAIN: dict[str, str] = {
    "ETH": "ethereum",
    "SOL": "solana",
    "ARB": "arbitrum",
    "BNB": "bsc",
    "MATIC": "polygon",
    "POL": "polygon",
}


def resolve_defi_chains(symbol: str, config_chains: list[str], *, symbol_aware: bool = True) -> list[str]:
    if not symbol_aware:
        return list(config_chains)
    base = symbol.split(":")[0].split("/")[0].upper()
    primary = SYMBOL_PRIMARY_CHAIN.get(base)
    if not primary:
        return list(config_chains)
    ordered = [primary]
    for chain in config_chains:
        if chain not in ordered:
            ordered.append(chain)
    return ordered


def _stablecoin_change_7d_pct(stable_data: dict, stable_mcap: float | None) -> float | None:
    pegged = stable_data.get("peggedAssets")
    if not isinstance(pegged, list) or not pegged or not stable_mcap:
        return None
    change_vals = [
        float(a.get("circulatingPrevWeekUSD", 0) or 0)
        for a in pegged
        if isinstance(a, dict) and a.get("circulatingPrevWeekUSD")
    ]
    if not change_vals:
        return None
    prev = sum(change_vals)
    if prev <= 0:
        return None
    return (stable_mcap - prev) / prev * 100


def _stablecoin_change_24h_pct(
    stable_data: dict,
    stable_mcap: float | None,
    change_7d: float | None,
) -> tuple[float | None, bool]:
    """Return (change_24h_pct, degraded). Prefer day-window fields; else 7d/7 proxy."""
    pegged = stable_data.get("peggedAssets")
    if isinstance(pegged, list) and pegged and stable_mcap:
        day_vals = [
            float(a.get("circulatingPrevDayUSD", 0) or 0)
            for a in pegged
            if isinstance(a, dict) and a.get("circulatingPrevDayUSD")
        ]
        if day_vals:
            prev = sum(day_vals)
            if prev > 0:
                return (stable_mcap - prev) / prev * 100, False
    if change_7d is not None:
        return change_7d / 7.0, True
    return None, False


class DefiLlamaSource:
    source_id = "defillama"
    data_kind = DataKind.DEFI

    def __init__(
        self,
        chains: list[str] | None = None,
        *,
        symbol_aware: bool = True,
    ) -> None:
        self._chains = chains or ["ethereum", "solana", "arbitrum"]
        self._symbol_aware = symbol_aware

    async def fetch(self, query: DataQuery) -> dict:
        chains = resolve_defi_chains(
            query.symbol,
            self._chains,
            symbol_aware=self._symbol_aware,
        )
        primary_chain = chains[0] if chains else None
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
                stable_resp, chains_resp = await asyncio.gather(
                    client.get(STABLECOINS_URL),
                    client.get(CHAINS_URL),
                )
                stable_resp.raise_for_status()
                chains_resp.raise_for_status()
                stable_data = stable_resp.json()
                chains_data = chains_resp.json()
        except Exception as exc:
            return {"status": "fetch_failed", "error": str(exc), "source": self.source_id}

        stable_mcap = None
        total = stable_data.get("totalCirculatingUSD") if isinstance(stable_data, dict) else None
        if isinstance(total, dict):
            stable_mcap = float(total.get("peggedUSD", 0) or 0) or None

        stable_change_7d = None
        if isinstance(stable_data, dict):
            stable_change_7d = _stablecoin_change_7d_pct(stable_data, stable_mcap)

        change_24h = None
        change_24h_degraded = False
        if isinstance(stable_data, dict):
            change_24h, change_24h_degraded = _stablecoin_change_24h_pct(
                stable_data,
                stable_mcap,
                stable_change_7d,
            )

        chain_rows: dict[str, dict] = {}
        if isinstance(chains_data, list):
            wanted = {CHAIN_NAME_MAP.get(c, c.title()): c for c in chains}
            for row in chains_data:
                if not isinstance(row, dict):
                    continue
                name = row.get("name", "")
                key = wanted.get(name)
                if key is None:
                    continue
                tvl = float(row.get("tvl", 0) or 0)
                change = row.get("change_7d")
                chain_rows[key] = {
                    "tvl_usd": tvl,
                    "tvl_change_7d_pct": float(change) if change is not None else None,
                }

        status = "available"
        if change_24h_degraded and change_24h is not None:
            status = "degraded"

        payload = {
            "status": status,
            "stablecoin_mcap_usd": stable_mcap,
            "stablecoin_change_7d_pct": stable_change_7d,
            "stablecoin_change_24h_pct": change_24h,
            "chains": chain_rows,
            "primary_chain": primary_chain,
            "source": self.source_id,
        }
        if change_24h_degraded and change_24h is not None:
            payload["stablecoin_change_24h_degraded"] = True
            payload["stablecoin_flow_proxy"] = change_24h
        return payload
