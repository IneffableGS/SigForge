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

_BINANCE_DEMO_FAPI = "https://demo-fapi.binance.com/fapi/v1"
_BINANCE_DEMO_FAPI_URLS = {
    "fapiPublic": _BINANCE_DEMO_FAPI,
    "fapiPrivate": _BINANCE_DEMO_FAPI,
    "fapiPublicV2": "https://demo-fapi.binance.com/fapi/v2",
    "fapiPrivateV2": "https://demo-fapi.binance.com/fapi/v2",
    "fapiPublicV3": "https://demo-fapi.binance.com/fapi/v3",
    "fapiPrivateV3": "https://demo-fapi.binance.com/fapi/v3",
}


def binance_fapi_urls_for(environment: Any) -> dict[str, str]:
    """Resolve Binance USDT-M futures REST URLs from an Environment Profile.

    Environment is a first-class selector; ``testnet=True`` alone no longer
    decides the endpoint (Demo != Classic Testnet).
    """

    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        BinanceEnvironmentProfile,
        DeprecatedTestnetError,
    )

    if isinstance(environment, str):
        environment = BinanceEnvironment(environment)
    if not isinstance(environment, BinanceEnvironment):
        raise ValueError(
            f"invalid Binance environment {environment!r}; "
            "must be BinanceEnvironment (mainnet|demo|testnet)"
        )
    if environment is BinanceEnvironment.TESTNET:
        raise DeprecatedTestnetError(
            "classic Binance Futures Testnet (testnet.binancefuture.com) is "
            "retired and fail-closed; use BinanceEnvironment.DEMO for the "
            "test environment"
        )
    profile = BinanceEnvironmentProfile.for_environment(environment)
    base = profile.endpoint.rstrip("/")
    return {
        "fapiPublic": f"{base}/fapi/v1",
        "fapiPrivate": f"{base}/fapi/v1",
        "fapiPublicV2": f"{base}/fapi/v2",
        "fapiPrivateV2": f"{base}/fapi/v2",
        "fapiPublicV3": f"{base}/fapi/v3",
        "fapiPrivateV3": f"{base}/fapi/v3",
    }


def create_binance_futures_testnet_exchange(
    *,
    api_key: str = "",
    api_secret: str = "",
    environment: Any = None,
) -> Any:
    """USDT-M demo/mainnet exchange via explicit fapi URLs.

    When ``environment`` is provided the URLs come from the Environment Profile
    and ``set_sandbox_mode`` is intentionally NOT called: ccxt's sandbox
    override would silently replace demo URLs with the classic testnet host.
    ``environment=None`` is fail-closed: the legacy implicit classic-testnet
    sandbox path is retired and must never be constructed.
    """
    import ccxt

    from sigforge.core.config.binance_env import EnvironmentValidationError

    if environment is None:
        raise EnvironmentValidationError(
            "explicit Binance environment required to construct an execution "
            "exchange (mainnet|demo); environment=None implied the retired "
            "classic testnet and is fail-closed"
        )

    urls = binance_fapi_urls_for(environment)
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
            "urls": {"api": urls},
        }
    )
    return exchange


def create_market_data_exchange(
    exchange_id: str = "binance",
    *,
    testnet: bool = False,
    market_type: MarketType = "future",
) -> Any:
    """Public ccxt client for universe / data layer market discovery (mainnet by default)."""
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
    """Shared ccxt Binance client for data layer data sources and execution."""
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
    environment: Any = None,
) -> Any:
    """Create ccxt client for execution (binance, okx)."""
    import ccxt

    exchange_id = exchange_id.lower()
    if exchange_id not in ("binance", "okx"):
        raise ValueError(f"unsupported execution exchange: {exchange_id}")

    cls = ccxt.binance if exchange_id == "binance" else ccxt.okx
    if (
        exchange_id == "binance"
        and market_type in ("future", "swap")
        and (testnet or environment is not None)
    ):
        return create_binance_futures_testnet_exchange(
            api_key=api_key,
            api_secret=api_secret,
            environment=environment,
        )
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
