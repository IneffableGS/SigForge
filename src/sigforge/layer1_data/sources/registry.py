from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from sigforge.core.config.settings import (
    EnvSettings,
    SigForgeSettings,
    load_provider_env_settings,
)
from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.cache import MarketDataCache
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind
from sigforge.layer1_data.sources.derivatives_stack import DerivativesStackSource
from sigforge.layer1_data.sources.defillama import DefiLlamaSource
from sigforge.layer1_data.sources.etf_flow import EtfFlowSource
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource
from sigforge.layer1_data.sources.hyperliquid import (
    HyperliquidFundingSource,
    HyperliquidOpenInterestSource,
)
from sigforge.layer1_data.sources.funding import (
    CcxtExchangeFundingSource,
    CcxtFundingSource,
    GateFundingSource,
)
from sigforge.layer1_data.sources.news import ArchivingNewsSource, RssNewsSource, StaticNewsSource
from sigforge.layer1_data.sources.onchain import build_free_onchain_stack
from sigforge.layer1_data.sources.ohlcv import CcxtExchangeOHLCVSource, CcxtOHLCVSource
from sigforge.layer1_data.sources.coingecko import CoinGeckoOHLCVSource
from sigforge.layer1_data.sources.open_interest import (
    CcxtExchangeOpenInterestSource,
    CcxtOpenInterestSource,
    GateOpenInterestSource,
)
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFuturesAggTradesSource,
    PublicBinanceFuturesMarkSource,
    PublicBinanceFuturesOHLCVSource,
    PublicBinanceFuturesOrderBookSource,
    PublicBinanceOHLCVSource,
    PublicBinanceOpenInterestSource,
    PublicBinanceVisionOHLCVSource,
)
from sigforge.layer1_data.sources.santiment.onchain import SantimentOnChainSource
from sigforge.layer1_data.sources.santiment.social import SantimentSocialSource
from sigforge.layer1_data.sources.social_stack import SocialStackSource

DataMarketMode = Literal["mainnet", "testnet"]


def _santiment_cache_dir(settings: SigForgeSettings, data_dir: str | None) -> Path | None:
    san = settings.data_providers.santiment
    if not san.enabled:
        return None
    cache_name = (san.cache_dir or "santiment").strip() or "santiment"
    if data_dir:
        return Path(data_dir) / cache_name
    return Path("data") / cache_name


def _optional_santiment_onchain(
    settings: SigForgeSettings,
    *,
    data_dir: str | None,
) -> SantimentOnChainSource | None:
    cache_dir = _santiment_cache_dir(settings, data_dir)
    if cache_dir is None:
        return None
    return SantimentOnChainSource(
        cache_dir=cache_dir,
        max_lag_days_for_primary=settings.data_providers.santiment.max_lag_days_for_primary,
    )


def _optional_santiment_social(
    settings: SigForgeSettings,
    *,
    data_dir: str | None,
) -> SantimentSocialSource | None:
    cache_dir = _santiment_cache_dir(settings, data_dir)
    if cache_dir is None:
        return None
    return SantimentSocialSource(cache_dir=cache_dir)


def _fallback_chain(
    sources: list,
    *,
    source_id: str,
    data_kind: DataKind,
    settings: SigForgeSettings,
) -> FallbackDataSource:
    return FallbackDataSource(
        sources,
        source_id=source_id,
        data_kind=data_kind,
        source_timeout_sec=settings.fallback_source_timeout_sec,
    )


def _provider_env(
    *,
    fred_api_key: str | None = None,
    etherscan_api_key: str | None = None,
    cryptoquant_api_key: str | None = None,
    coinglass_api_key: str | None = None,
    coinalyze_api_key: str | None = None,
) -> tuple[str, str, str, str, str]:
    env = load_provider_env_settings()
    fred = fred_api_key if fred_api_key is not None else env.fred_api_key
    eth = etherscan_api_key if etherscan_api_key is not None else env.etherscan_api_key
    cq = cryptoquant_api_key if cryptoquant_api_key is not None else env.cryptoquant_api_key
    cg = coinglass_api_key if coinglass_api_key is not None else env.coinglass_api_key
    ca = coinalyze_api_key if coinalyze_api_key is not None else env.coinalyze_api_key
    return fred, eth, cq, cg, ca


def data_providers_status(
    settings: SigForgeSettings,
    *,
    fred_api_key: str | None = None,
    etherscan_api_key: str | None = None,
    cryptoquant_api_key: str | None = None,
    coinglass_api_key: str | None = None,
    coinalyze_api_key: str | None = None,
) -> dict[str, dict[str, bool | str | int | list]]:
    """Report configured vs active data providers (for doctor)."""
    env = load_provider_env_settings()
    fred_env = fred_api_key if fred_api_key is not None else env.fred_api_key
    eth_env = etherscan_api_key if etherscan_api_key is not None else env.etherscan_api_key
    cq_env = cryptoquant_api_key if cryptoquant_api_key is not None else env.cryptoquant_api_key
    cg_env = coinglass_api_key if coinglass_api_key is not None else env.coinglass_api_key
    ca_env = coinalyze_api_key if coinalyze_api_key is not None else env.coinalyze_api_key
    dp = settings.data_providers
    lf = dp.liquidation_feed

    def _row(enabled: bool, key: str, active: bool) -> dict[str, bool | str]:
        if not enabled:
            return {"enabled": False, "configured": bool(key), "active": False, "status": "disabled"}
        if not key:
            return {"enabled": True, "configured": False, "active": False, "status": "enabled_no_key"}
        return {"enabled": True, "configured": True, "active": active, "status": "active"}

    onchain_providers = list(dp.onchain.providers)
    cq_in_stack = "cryptoquant" in onchain_providers
    etf = dp.etf_flow
    etf_enabled = etf.enabled and etf.provider != "disabled" and dp.derivatives_extra_enabled
    etf_url_configured = bool((etf.url or "").strip())
    etf_dir_name = (etf.dir or "").strip()
    etf_dir = Path(etf_dir_name) if etf_dir_name else None
    if etf_dir is not None and not etf_dir.is_absolute():
        etf_dir = Path("data") / etf_dir
    etf_file_configured = bool(
        etf_dir is not None and etf_dir.is_dir() and any(etf_dir.glob("*.json"))
    )
    etf_configured = etf_url_configured or etf_file_configured
    if not etf_enabled:
        etf_row: dict[str, bool | str] = {
            "enabled": False,
            "configured": etf_configured,
            "active": False,
            "status": "disabled",
            "provider": etf.provider,
        }
    elif not etf_configured:
        etf_row = {
            "enabled": True,
            "configured": False,
            "active": False,
            "status": "enabled_no_url",
            "provider": etf.provider,
        }
    else:
        etf_row = {
            "enabled": True,
            "configured": True,
            "active": True,
            "status": "active",
            "provider": etf.provider,
        }

    san = dp.santiment
    san_key = (env.santiment_api_key or "").strip()
    san_cache_name = (san.cache_dir or "santiment").strip() or "santiment"
    san_cache_dir = Path("data") / san_cache_name
    san_cache_files = (
        sum(1 for _ in san_cache_dir.rglob("*.json")) if san_cache_dir.is_dir() else 0
    )
    santiment_row: dict[str, bool | str | int] = {
        "enabled": bool(san.enabled),
        "configured": bool(san_key),
        "cache_files": san_cache_files,
    }

    return {
        "coinglass": _row(
            dp.coinglass_enabled and dp.derivatives_extra_enabled,
            cg_env,
            dp.coinglass_enabled and dp.derivatives_extra_enabled and bool(cg_env),
        ),
        "coinalyze": _row(
            lf.enabled and lf.coinalyze_enabled and dp.derivatives_extra_enabled,
            ca_env,
            lf.enabled and lf.coinalyze_enabled and dp.derivatives_extra_enabled and bool(ca_env),
        ),
        "liquidation_feed": {
            "enabled": lf.enabled and dp.derivatives_extra_enabled,
            "binance_ws": lf.binance_ws_enabled,
            "xoomar": lf.xoomar_enabled,
            "ws_autostart": lf.ws_autostart,
            "rollup_db": lf.rollup_db,
            "status": "active" if lf.enabled and dp.derivatives_extra_enabled else "disabled",
        },
        "etf_flow": etf_row,
        "santiment": santiment_row,
        "cryptoquant": _row(cq_in_stack, cq_env, cq_in_stack and bool(cq_env)),
        "fred": _row(dp.fred_enabled, fred_env, bool(fred_env) if dp.fred_enabled else False),
        "onchain_stack": {
            "enabled": True,
            "providers": onchain_providers,
            "etherscan_configured": bool(eth_env),
            "cryptoquant_configured": bool(cq_env),
            "status": "active",
        },
    }


def _mainnet_ccxt_future_exchange():
    return create_binance_exchange(
        api_key="",
        api_secret="",
        testnet=False,
        market_type="future",
    )


def _mainnet_ccxt_ohlcv(market_type: Literal["spot", "future"]):
    return CcxtOHLCVSource(
        create_binance_exchange(
            api_key="",
            api_secret="",
            testnet=False,
            market_type=market_type,
        )
    )


def _binance_ohlcv_fallback_sources(
    env: EnvSettings | None = None,
    *,
    include_futures: bool = True,
    include_ccxt: tuple[Literal["spot", "future"], ...] = ("future", "spot"),
) -> list:
    """Spot vision mirror first — works when api.binance.com / fapi return HTTP 451."""
    env = env or EnvSettings()
    sources: list = []
    custom = (env.spot_api_base or "").strip()
    if custom:
        sources.append(PublicBinanceOHLCVSource(base_url=custom))
    sources.append(PublicBinanceVisionOHLCVSource())
    if include_futures:
        sources.append(PublicBinanceFuturesOHLCVSource())
    sources.append(PublicBinanceOHLCVSource())
    for market_type in include_ccxt:
        sources.append(_mainnet_ccxt_ohlcv(market_type))
    sources.append(CcxtExchangeOHLCVSource("bybit", market_type="linear"))
    sources.append(CoinGeckoOHLCVSource())
    return sources


def _mainnet_ccxt_funding():
    return CcxtFundingSource(_mainnet_ccxt_future_exchange())


def _perp_funding_fallback_sources() -> list:
    return [
        PublicBinanceFuturesMarkSource(),
        _mainnet_ccxt_funding(),
        CcxtExchangeFundingSource("bybit", market_type="linear"),
        GateFundingSource(),
        HyperliquidFundingSource(),
    ]


def _perp_open_interest_fallback_sources() -> list:
    return [
        PublicBinanceOpenInterestSource(),
        CcxtExchangeOpenInterestSource("bybit", market_type="linear"),
        CcxtExchangeOpenInterestSource("binance", market_type="future"),
        GateOpenInterestSource(),
        HyperliquidOpenInterestSource(),
    ]


def _register_news(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    data_dir: str | None = None,
) -> None:
    archive = None
    if data_dir:
        from pathlib import Path

        from sigforge.layer1_data.news_archive import NewsArchive

        archive = NewsArchive(Path(data_dir) / "news_archive.db")

    def _wrap(source):
        return ArchivingNewsSource(source, archive) if archive is not None else source

    if settings.news_feeds:
        sources: list = [_wrap(RssNewsSource(settings.news_feeds))]
        ws = settings.data_providers.web_scrape
        if ws.enabled and (ws.global_urls or ws.symbol_urls):
            from sigforge.layer1_data.sources.web_scrape.news_source import ObscuraWebNewsSource

            sources.insert(
                0,
                _wrap(
                    ObscuraWebNewsSource(
                        urls=ws.global_urls,
                        symbol_urls=ws.symbol_urls,
                        allowed_domains=ws.allowed_domains,
                        obscura_cmd=ws.obscura_cmd,
                        max_chars=ws.max_chars,
                    )
                ),
            )
        hub.register(
            _fallback_chain(
                sources,
                source_id="fallback_news",
                data_kind=DataKind.NEWS,
                settings=settings,
            )
        )
    # No news_feeds → do not register NEWS (hub skips optional news fetch)


def _register_diverse_data(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    fred_api_key: str | None = None,
    etherscan_api_key: str | None = None,
    cryptoquant_api_key: str | None = None,
    coinglass_api_key: str | None = None,
    coinalyze_api_key: str | None = None,
    data_dir: str | None = None,
) -> None:
    providers = settings.data_providers
    fred_key, eth_key, cq_key, cg_key, ca_key = _provider_env(
        fred_api_key=fred_api_key,
        etherscan_api_key=etherscan_api_key,
        cryptoquant_api_key=cryptoquant_api_key,
        coinglass_api_key=coinglass_api_key,
        coinalyze_api_key=coinalyze_api_key,
    )
    fred_active = fred_key if providers.fred_enabled and fred_key else ""

    hub.register(
        build_free_onchain_stack(
            providers,
            etherscan_api_key=eth_key,
            cryptoquant_api_key=cq_key,
            santiment=_optional_santiment_onchain(settings, data_dir=data_dir),
        )
    )

    if providers.derivatives_extra_enabled:
        etf_cfg = providers.etf_flow
        etf_source = None
        if etf_cfg.enabled and etf_cfg.provider != "disabled":
            etf_dir = (etf_cfg.dir or "").strip()
            if data_dir and etf_dir:
                etf_dir_path = str(Path(data_dir) / etf_dir)
            else:
                etf_dir_path = etf_dir
            etf_source = EtfFlowSource(
                enabled=etf_cfg.enabled,
                provider=etf_cfg.provider,
                url=etf_cfg.url,
                api_key=etf_cfg.api_key,
                api_key_header=etf_cfg.api_key_header,
                dir_path=etf_dir_path,
                max_age_days=etf_cfg.max_age_days,
            )
        lf = providers.liquidation_feed
        rollup_path = lf.rollup_db
        if data_dir:
            rollup_path = str(Path(data_dir) / lf.rollup_db)
        hub.register(
            DerivativesStackSource(
                cg_key,
                coinglass_enabled=providers.coinglass_enabled,
                coinalyze_api_key=ca_key,
                coinalyze_enabled=lf.enabled and lf.coinalyze_enabled,
                binance_rollup_enabled=lf.enabled and lf.binance_ws_enabled,
                binance_rollup_db_path=rollup_path,
                binance_ws_autostart=lf.ws_autostart,
                xoomar_enabled=lf.enabled and lf.xoomar_enabled,
                etf_source=etf_source,
            )
        )

    if providers.defi_enabled:
        hub.register(
            DefiLlamaSource(
                chains=settings.defi_chains,
                symbol_aware=providers.defi_symbol_aware,
            )
        )

    hub.register(EnhancedMacroSource(fred_active))


def register_binance_futures_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    fred_api_key: str | None = None,
    etherscan_api_key: str | None = None,
    cryptoquant_api_key: str | None = None,
    data_dir: str | None = None,
) -> None:
    """Binance USDT-M mainnet: perp klines, depth, aggTrades, mark/funding, OI."""
    hub.register(
        _fallback_chain(
            _binance_ohlcv_fallback_sources(),
            source_id="binance_futures_ohlcv",
            data_kind=DataKind.OHLCV,
            settings=settings,
        )
    )
    hub.register(
        _fallback_chain(
            _perp_funding_fallback_sources(),
            source_id="binance_futures_mark",
            data_kind=DataKind.FUNDING,
            settings=settings,
        )
    )
    hub.register(
        _fallback_chain(
            _perp_open_interest_fallback_sources(),
            source_id="binance_futures_open_interest",
            data_kind=DataKind.OPEN_INTEREST,
            settings=settings,
        )
    )
    hub.register(PublicBinanceFuturesOrderBookSource())
    hub.register(
        PublicBinanceFuturesAggTradesSource(
            whale_threshold_usdt=settings.whale_trade_threshold_usdt
        )
    )
    hub.register(
        SocialStackSource(
            cryptopanic_enabled=settings.social.cryptopanic_enabled,
            santiment=_optional_santiment_social(settings, data_dir=data_dir),
        )
    )
    _register_news(hub, settings, data_dir=data_dir)
    _register_diverse_data(
        hub,
        settings,
        fred_api_key=fred_api_key,
        etherscan_api_key=etherscan_api_key,
        cryptoquant_api_key=cryptoquant_api_key,
        data_dir=data_dir,
    )
    # Profile-isolated orderbook timeseries store (listener is
    # lazy-started at factor consumption; never breaks source registration).
    try:
        import logging

        from sigforge.layer1_data.sources.orderbook.wiring import wire_orderbook_feed

        wire_orderbook_feed(settings, data_dir)
    except Exception:  # noqa: BLE001 - feed wiring must never break sources
        logging.getLogger(__name__).warning(
            "orderbook feed wiring skipped", exc_info=True
        )
    # Profile-isolated trades timeseries store (listener is
    # lazy-started at factor consumption; never breaks source registration).
    try:
        import logging

        from sigforge.layer1_data.sources.trades.wiring import wire_trades_feed

        wire_trades_feed(settings, data_dir)
    except Exception:  # noqa: BLE001 - feed wiring must never break sources
        logging.getLogger(__name__).warning(
            "trades feed wiring skipped", exc_info=True
        )


def register_binance_spot_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    fred_api_key: str | None = None,
    etherscan_api_key: str | None = None,
    cryptoquant_api_key: str | None = None,
    data_dir: str | None = None,
) -> None:
    hub.register(
        _fallback_chain(
            _binance_ohlcv_fallback_sources(
                include_futures=False,
                include_ccxt=("spot", "future"),
            ),
            source_id="mainnet_ohlcv",
            data_kind=DataKind.OHLCV,
            settings=settings,
        )
    )
    hub.register(
        _fallback_chain(
            _perp_funding_fallback_sources(),
            source_id="mainnet_funding",
            data_kind=DataKind.FUNDING,
            settings=settings,
        )
    )
    hub.register(
        _fallback_chain(
            _perp_open_interest_fallback_sources(),
            source_id="mainnet_open_interest",
            data_kind=DataKind.OPEN_INTEREST,
            settings=settings,
        )
    )
    hub.register(
        SocialStackSource(
            cryptopanic_enabled=settings.social.cryptopanic_enabled,
            santiment=_optional_santiment_social(settings, data_dir=data_dir),
        )
    )
    _register_news(hub, settings, data_dir=data_dir)
    _register_diverse_data(
        hub,
        settings,
        fred_api_key=fred_api_key,
        etherscan_api_key=etherscan_api_key,
        cryptoquant_api_key=cryptoquant_api_key,
        data_dir=data_dir,
    )


def register_mainnet_analysis_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    data_dir: str | None = None,
) -> None:
    """Option A: mainnet data; futures profile when market_type=future."""
    if settings.market_type == "future":
        register_binance_futures_sources(hub, settings, data_dir=data_dir)
    else:
        register_binance_spot_sources(hub, settings, data_dir=data_dir)


def register_market_data_sources(
    hub: MarketDataHub,
    env: EnvSettings,
    settings: SigForgeSettings,
    *,
    spot_client: Any | None = None,
    future_client: Any | None = None,
    data_dir: str | None = None,
) -> tuple[Any, Any] | None:
    mode = settings.data_market_mode
    if mode == "mainnet":
        register_mainnet_analysis_sources(hub, settings, data_dir=data_dir)
        return None

    return register_ccxt_sources(
        hub,
        env,
        settings,
        spot_client=spot_client,
        future_client=future_client,
    )


def register_ccxt_sources(
    hub: MarketDataHub,
    env: EnvSettings,
    settings: SigForgeSettings,
    *,
    spot_client: Any | None = None,
    future_client: Any | None = None,
) -> tuple[Any, Any]:
    testnet = settings.testnet and env.testnet
    spot = spot_client or create_binance_exchange(
        api_key=env.api_key,
        api_secret=env.api_secret,
        testnet=testnet,
        market_type="spot",
    )
    future = future_client or create_binance_exchange(
        api_key=env.api_key,
        api_secret=env.api_secret,
        testnet=testnet,
        market_type="future",
    )

    hub.register(
        _fallback_chain(
            [
                CcxtOHLCVSource(spot),
                PublicBinanceVisionOHLCVSource(),
                PublicBinanceOHLCVSource(),
            ],
            source_id="fallback_ohlcv",
            data_kind=DataKind.OHLCV,
            settings=settings,
        )
    )
    hub.register(CcxtFundingSource(future))
    hub.register(CcxtOpenInterestSource(future))
    hub.register(
        SocialStackSource(
            cryptopanic_enabled=settings.social.cryptopanic_enabled,
            santiment=_optional_santiment_social(settings, data_dir=None),
        )
    )
    _register_news(hub, settings)
    _register_diverse_data(hub, settings)

    return spot, future


def attach_cache(hub: MarketDataHub, settings: SigForgeSettings, cache_db: str) -> None:
    hub._cache = MarketDataCache(  # noqa: SLF001
        db_path=cache_db,
        ttl_sec=settings.data_cache_ttl_sec,
        ttl_by_kind=settings.data_cache_ttl_by_kind,
    )
