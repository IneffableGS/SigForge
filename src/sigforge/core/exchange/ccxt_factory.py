from __future__ import annotations

from typing import Any, Literal

MarketType = Literal["spot", "future"]


def create_market_data_exchange(
    exchange_id: str = "binance",
    *,
    testnet: bool = False,
    market_type: MarketType = "future",
) -> Any:
    """Public ccxt client for universe / L1 market discovery (mainnet by default)."""
    import ccxt

    exchange_id = exchange_id.lower()
    if exchange_id not in ("binance", "okx", "bybit"):
        raise ValueError(f"unsupported market data exchange: {exchange_id}")

    cls = getattr(ccxt, exchange_id)
    exchange = cls(
        {
            "enableRateLimit": True,
            "options": {"defaultType": market_type},
        }
    )
    if testnet and exchange_id == "binance":
        exchange.set_sandbox_mode(True)
    return exchange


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


def create_execution_exchange(
    *,
    exchange_id: str = "binance",
    api_key: str = "",
    api_secret: str = "",
    testnet: bool = True,
    market_type: MarketType = "spot",
) -> Any:
    """Create ccxt client for L5 execution (binance, okx)."""
    import ccxt

    exchange_id = exchange_id.lower()
    if exchange_id not in ("binance", "okx"):
        raise ValueError(f"unsupported execution exchange: {exchange_id}")

    cls = ccxt.binance if exchange_id == "binance" else ccxt.okx
    exchange = cls(
        {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": market_type},
        }
    )
    if testnet and exchange_id == "binance":
        exchange.set_sandbox_mode(True)
    return exchange
