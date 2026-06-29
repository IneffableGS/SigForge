from __future__ import annotations

from typing import Any, Literal

MarketType = Literal["spot", "future", "swap", "linear"]


def _ccxt_config(**extra: Any) -> dict[str, Any]:
    from sigforge.core.config.proxy import ccxt_proxies_from_env

    cfg: dict[str, Any] = {"enableRateLimit": True, **extra}
    proxies = ccxt_proxies_from_env()
    if proxies:
        cfg["proxies"] = proxies
    return cfg


_BINANCE_TESTNET_FAPI = "https://testnet.binancefuture.com/fapi/v1"
_BINANCE_TESTNET_FAPI_URLS = {
    "fapiPublic": _BINANCE_TESTNET_FAPI,
    "fapiPrivate": _BINANCE_TESTNET_FAPI,
    "fapiPublicV2": "https://testnet.binancefuture.com/fapi/v2",
    "fapiPrivateV2": "https://testnet.binancefuture.com/fapi/v2",
    "fapiPublicV3": "https://testnet.binancefuture.com/fapi/v3",
    "fapiPrivateV3": "https://testnet.binancefuture.com/fapi/v3",
}


def create_binance_futures_testnet_exchange(
    *,
    api_key: str = "",
    api_secret: str = "",
) -> Any:
    """USDT-M testnet via explicit fapi URLs (ccxt futures sandbox is deprecated)."""
    import ccxt

    exchange = ccxt.binance(
        {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {
                "defaultType": "swap",
                "sandboxMode": True,
                "adjustForTimeDifference": True,
                "fetchCurrencies": False,
                "fetchMargins": False,
                "fetchMarkets": {"types": ["linear"]},
                "disableFuturesSandboxWarning": True,
            },
            "urls": {"api": dict(_BINANCE_TESTNET_FAPI_URLS)},
        }
    )
    exchange.set_sandbox_mode(True)
    return exchange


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
        _ccxt_config(
            timeout=12000,
            options={"defaultType": market_type},
        )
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
        _ccxt_config(
            apiKey=api_key,
            secret=api_secret,
            options={"defaultType": market_type},
        )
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
    if testnet and exchange_id == "binance" and market_type in ("future", "swap"):
        return create_binance_futures_testnet_exchange(api_key=api_key, api_secret=api_secret)
    exchange = cls(
        _ccxt_config(
            apiKey=api_key,
            secret=api_secret,
            options={"defaultType": market_type},
        )
    )
    if testnet and exchange_id == "binance":
        exchange.set_sandbox_mode(True)
    return exchange
