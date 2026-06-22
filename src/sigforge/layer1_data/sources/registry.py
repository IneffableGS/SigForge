from __future__ import annotations

from typing import Any, Literal

from sigforge.core.config.settings import EnvSettings, SigForgeSettings
from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.cache import MarketDataCache
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.funding import CcxtFundingSource
from sigforge.layer1_data.sources.macro_market import GlobalMacroSource
from sigforge.layer1_data.sources.news import RssNewsSource, StaticNewsSource
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
from sigforge.layer1_data.sources.open_interest import CcxtOpenInterestSource
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFundingSource,
    PublicBinanceNewsSource,
    PublicBinanceOHLCVSource,
    PublicBinanceOpenInterestSource,
)
from sigforge.layer1_data.sources.social import FearGreedSource

DataMarketMode = Literal["mainnet", "testnet"]


def register_mainnet_analysis_sources(hub: MarketDataHub, settings: SigForgeSettings) -> None:
    """Option A: analysis always uses mainnet public + global feeds (no testnet data)."""
    hub.register(
        FallbackDataSource(
            [PublicBinanceOHLCVSource()],
            source_id="mainnet_ohlcv",
            data_kind=DataKind.OHLCV,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceFundingSource()],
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

    hub.register(DerivedOnChainSource())
    hub.register(GlobalMacroSource())


def register_market_data_sources(
    hub: MarketDataHub,
    env: EnvSettings,
    settings: SigForgeSettings,
    *,
    spot_client: Any | None = None,
    future_client: Any | None = None,
) -> tuple[Any, Any] | None:
    """Register hub sources according to data_market_mode (default mainnet for analysis)."""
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
    """Register ccxt sources (testnet when env/settings say so) — legacy / data_market_mode=testnet."""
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

    hub.register(DerivedOnChainSource())
    hub.register(GlobalMacroSource())

    return spot, future


def attach_cache(hub: MarketDataHub, settings: SigForgeSettings, cache_db: str) -> None:
    hub._cache = MarketDataCache(db_path=cache_db, ttl_sec=settings.data_cache_ttl_sec)  # noqa: SLF001
