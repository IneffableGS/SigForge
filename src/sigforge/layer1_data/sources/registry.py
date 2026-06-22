from __future__ import annotations

from typing import Any

from sigforge.core.config.settings import EnvSettings, SigForgeSettings
from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.cache import MarketDataCache
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.sources.funding import CcxtFundingSource
from sigforge.layer1_data.sources.macro_market import GlobalMacroSource
from sigforge.layer1_data.sources.news import RssNewsSource, StaticNewsSource
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
from sigforge.layer1_data.sources.open_interest import CcxtOpenInterestSource
from sigforge.layer1_data.sources.social import FearGreedSource
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.public_binance import PublicBinanceNewsSource, PublicBinanceOHLCVSource
from sigforge.layer1_data.models import DataKind


def register_ccxt_sources(
    hub: MarketDataHub,
    env: EnvSettings,
    settings: SigForgeSettings,
    *,
    spot_client: Any | None = None,
    future_client: Any | None = None,
) -> tuple[Any, Any]:
    """Register live ccxt data sources; returns (spot_client, future_client)."""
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
