from __future__ import annotations

from typing import Any, Literal

MarketType = Literal["spot", "future"]


def create_binance_exchange(
    *,
    api_key: str = "",
    api_secret: str = "",
    testnet: bool = True,
    market_type: MarketType = "spot",
) -> Any:
    """Shared ccxt Binance client for L1 data sources and L5 execution."""
    import ccxt

    exchange = ccxt.binance(
        {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": market_type},
        }
    )
    if testnet:
        exchange.set_sandbox_mode(True)
    return exchange
