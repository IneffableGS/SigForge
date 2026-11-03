from __future__ import annotations

from sigforge.layer1_data.http_client import market_data_http_client
from sigforge.layer1_data.models import DataKind, DataQuery


HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"


def _hyperliquid_asset(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.split("/")[0].upper()


async def _fetch_asset_ctx(symbol: str) -> dict:
    """Fetch Hyperliquid public asset context (free info API, no auth)."""
    asset = _hyperliquid_asset(symbol)
    async with market_data_http_client(timeout=15.0) as client:
        resp = await client.post(HYPERLIQUID_INFO_URL, json={"type": "metaAndAssetCtxs"})
        resp.raise_for_status()
        payload = resp.json()
    if not isinstance(payload, list) or len(payload) < 2:
        raise RuntimeError("hyperliquid metaAndAssetCtxs malformed")
    for ctx in payload[1]:
        if isinstance(ctx, dict) and ctx.get("coin") == asset:
            return ctx
    raise RuntimeError(f"hyperliquid asset ctx missing for {asset}")


class HyperliquidFundingSource:
    """Funding rate via Hyperliquid public info API (HA Arena decision layer source)."""

    source_id = "hyperliquid_funding"
    data_kind = DataKind.FUNDING

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        ctx = await _fetch_asset_ctx(query.symbol)
        funding = ctx.get("funding")
        if funding is None:
            raise RuntimeError("hyperliquid funding missing")
        out = {"funding_rate": float(funding)}
        if ctx.get("markPx") is not None:
            out["mark_price"] = float(ctx["markPx"])
        return out


class HyperliquidOpenInterestSource:
    """Open interest via Hyperliquid public info API (HA Arena decision layer source)."""

    source_id = "hyperliquid_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        ctx = await _fetch_asset_ctx(query.symbol)
        oi = ctx.get("openInterest")
        if oi is None:
            raise RuntimeError("hyperliquid open interest missing")
        return {"open_interest": float(oi)}
