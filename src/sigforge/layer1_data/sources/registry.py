from __future__ import annotations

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
from sigforge.layer1_data.sources.binance_derivatives import BinanceDerivativesSource
from sigforge.layer1_data.sources.coinglass.derivatives import CoinglassDerivativesSource
from sigforge.layer1_data.sources.defillama import DefiLlamaSource
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource
from sigforge.layer1_data.sources.funding import CcxtFundingSource
from sigforge.layer1_data.sources.news import RssNewsSource, StaticNewsSource
from sigforge.layer1_data.sources.onchain_composite import MergedOnChainSource
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
from sigforge.layer1_data.sources.open_interest import CcxtOpenInterestSource
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFuturesAggTradesSource,
    PublicBinanceFuturesMarkSource,
    PublicBinanceFuturesOHLCVSource,
    PublicBinanceFuturesOrderBookSource,
    PublicBinanceNewsSource,
    PublicBinanceOHLCVSource,
    PublicBinanceOpenInterestSource,
)
from sigforge.layer1_data.sources.social import FearGreedSource

DataMarketMode = Literal["mainnet", "testnet"]


def _register_news(hub: MarketDataHub, settings: SigForgeSettings) -> None:
    if settings.news_feeds:
        hub.register(
            FallbackDataSource(
                [RssNewsSource(settings.news_feeds), PublicBinanceNewsSource()],
                source_id="fallback_news",
                data_kind=DataKind.NEWS,
            )
        )
    else:
        hub.register(
            FallbackDataSource(
                [StaticNewsSource([]), PublicBinanceNewsSource()],
                source_id="fallback_news",
                data_kind=DataKind.NEWS,
            )
        )


def _register_diverse_data(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    coinglass_api_key: str = "",
    glassnode_api_key: str = "",
    fred_api_key: str = "",
) -> None:
    providers = settings.data_providers
    cg_key = coinglass_api_key if providers.coinglass_enabled else ""
    gn_key = glassnode_api_key if providers.glassnode_enabled else ""
    fred_key = fred_api_key if providers.fred_enabled else ""

    hub.register(
        MergedOnChainSource(
            coinglass_api_key=cg_key,
            glassnode_api_key=gn_key,
        )
    )

    if providers.derivatives_extra_enabled:
        hub.register(
            FallbackDataSource(
                [CoinglassDerivativesSource(cg_key), BinanceDerivativesSource()],
                source_id="fallback_derivatives",
                data_kind=DataKind.DERIVATIVES,
            )
        )

    if providers.defi_enabled:
        hub.register(
            DefiLlamaSource(
                chains=settings.defi_chains,
                symbol_aware=providers.defi_symbol_aware,
            )
        )

    hub.register(EnhancedMacroSource(fred_key))


def register_binance_futures_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    coinglass_api_key: str = "",
    glassnode_api_key: str = "",
    fred_api_key: str = "",
) -> None:
    """Binance USDT-M mainnet: perp klines, depth, aggTrades, mark/funding, OI."""
    hub.register(
        FallbackDataSource(
            [PublicBinanceFuturesOHLCVSource()],
            source_id="binance_futures_ohlcv",
            data_kind=DataKind.OHLCV,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceFuturesMarkSource()],
            source_id="binance_futures_mark",
            data_kind=DataKind.FUNDING,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceOpenInterestSource()],
            source_id="binance_futures_oi",
            data_kind=DataKind.OPEN_INTEREST,
        )
    )
    hub.register(PublicBinanceFuturesOrderBookSource())
    hub.register(PublicBinanceFuturesAggTradesSource())
    hub.register(FearGreedSource())
    _register_news(hub, settings)
    _register_diverse_data(
        hub,
        settings,
        coinglass_api_key=coinglass_api_key,
        glassnode_api_key=glassnode_api_key,
        fred_api_key=fred_api_key,
    )


def register_binance_spot_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    coinglass_api_key: str = "",
    glassnode_api_key: str = "",
    fred_api_key: str = "",
) -> None:
    hub.register(
        FallbackDataSource(
            [PublicBinanceOHLCVSource()],
            source_id="mainnet_ohlcv",
            data_kind=DataKind.OHLCV,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceFuturesMarkSource()],
            source_id="mainnet_funding",
            data_kind=DataKind.FUNDING,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceOpenInterestSource()],
            source_id="mainnet_open_interest",
            data_kind=DataKind.OPEN_INTEREST,
        )
    )
    hub.register(FearGreedSource())
    _register_news(hub, settings)
    _register_diverse_data(
        hub,
        settings,
        coinglass_api_key=coinglass_api_key,
        glassnode_api_key=glassnode_api_key,
        fred_api_key=fred_api_key,
    )


def register_mainnet_analysis_sources(
    hub: MarketDataHub,
    settings: SigForgeSettings,
    *,
    coinglass_api_key: str | None = None,
) -> None:
    """Option A: mainnet data; futures profile when market_type=future."""
    key = coinglass_api_key
    if key is None:
        providers = load_provider_env_settings()
        key = providers.coinglass_api_key
        gn_key = providers.glassnode_api_key
        fred_key = providers.fred_api_key
    else:
        providers = load_provider_env_settings()
        gn_key = providers.glassnode_api_key
        fred_key = providers.fred_api_key
    if settings.market_type == "future":
        register_binance_futures_sources(
            hub,
            settings,
            coinglass_api_key=key,
            glassnode_api_key=gn_key,
            fred_api_key=fred_key,
        )
    else:
        register_binance_spot_sources(
            hub,
            settings,
            coinglass_api_key=key,
            glassnode_api_key=gn_key,
            fred_api_key=fred_key,
        )


def register_market_data_sources(
    hub: MarketDataHub,
    env: EnvSettings,
    settings: SigForgeSettings,
    *,
    spot_client: Any | None = None,
    future_client: Any | None = None,
) -> tuple[Any, Any] | None:
    mode = settings.data_market_mode
    if mode == "mainnet":
        register_mainnet_analysis_sources(hub, settings)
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
        FallbackDataSource(
            [
                CcxtOHLCVSource(spot),
                PublicBinanceOHLCVSource(),
            ],
            source_id="fallback_ohlcv",
            data_kind=DataKind.OHLCV,
        )
    )
    hub.register(CcxtFundingSource(future))
    hub.register(CcxtOpenInterestSource(future))
    hub.register(FearGreedSource())
    _register_news(hub, settings)
    providers = load_provider_env_settings()
    _register_diverse_data(
        hub,
        settings,
        coinglass_api_key=providers.coinglass_api_key,
        glassnode_api_key=providers.glassnode_api_key,
        fred_api_key=providers.fred_api_key,
    )

    return spot, future


def attach_cache(hub: MarketDataHub, settings: SigForgeSettings, cache_db: str) -> None:
    hub._cache = MarketDataCache(db_path=cache_db, ttl_sec=settings.data_cache_ttl_sec)  # noqa: SLF001
