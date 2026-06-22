from __future__ import annotations

import asyncio
from typing import Any, Literal

from sigforge.core.config.settings import EnvSettings, SigForgeSettings, load_env_settings, load_sigforge_settings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.registry import attach_cache, register_ccxt_sources


async def probe_testnet_connectivity(
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    *,
    symbol: str = "BTC/USDT",
) -> dict[str, Any]:
    """Verify API keys and ccxt public/private endpoints."""
    env = env or load_env_settings()
    settings = settings or load_sigforge_settings()
    if not env.is_configured:
        return {"ok": False, "error": "BINANCE_API_KEY / BINANCE_API_SECRET 未配置"}

    hub = MarketDataHub()
    spot, future = register_ccxt_sources(hub, env, settings)
    del spot, future

    try:
        snapshot = await hub.get_snapshot(
            SnapshotQuery(symbol=symbol, timeframe=settings.default_timeframe, ohlcv_limit=10),
            publish=False,
        )
    except Exception as exc:
        return {"ok": False, "error": f"MarketDataHub 拉取失败: {exc}"}

    return {
        "ok": True,
        "symbol": symbol,
        "ohlcv_bars": len(snapshot.ohlcv),
        "last_close": snapshot.ohlcv[-1].close if snapshot.ohlcv else None,
        "funding_rate": snapshot.funding_rate,
        "open_interest": snapshot.open_interest,
        "fear_greed_index": snapshot.fear_greed_index,
        "testnet": settings.testnet and env.testnet,
    }


def probe_testnet_sync(**kwargs) -> dict[str, Any]:
    return asyncio.run(probe_testnet_connectivity(**kwargs))
