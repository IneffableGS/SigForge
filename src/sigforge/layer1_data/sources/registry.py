from __future__ import annotations

from typing import Any, Literal

from sigforge.core.config.settings import (
    DataProvidersSettings,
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
from sigforge.layer1_data.sources.news import ArchivingNewsSource, RssNewsSource, StaticNewsSource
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


def _effective_paid_provider_keys(
    providers: DataProvidersSettings,
    *,
    coinglass_api_key: str = "",
    glassnode_api_key: str = "",
) -> tuple[str, str]:
    """Only activate paid on-chain/derivatives sources when enabled **and** key is present."""
    cg = coinglass_api_key if providers.coinglass_enabled and coinglass_api_key else ""
    gn = glassnode_api_key if providers.glassnode_enabled and glassnode_api_key else ""
    return cg, gn


def data_providers_status(
    settings: SigForgeSettings,
    *,
    coinglass_api_key: str | None = None,
    glassnode_api_key: str | None = None,
    fred_api_key: str | None = None,
) -> dict[str, dict[str, bool | str]]:
    """Report configured vs active paid data providers (for doctor)."""
    env = load_provider_env_settings()
    cg_env = coinglass_api_key if coinglass_api_key is not None else env.coinglass_api_key
    gn_env = glassnode_api_key if glassnode_api_key is not None else env.glassnode_api_key
    fred_env = fred_api_key if fred_api_key is not None else env.fred_api_key
    dp = settings.data_providers
    cg_active, gn_active = _effective_paid_provider_keys(dp, coinglass_api_key=cg_env, glassnode_api_key=gn_env)

    def _row(enabled: bool, key: str, active: bool) -> dict[str, bool | str]:
        if not enabled:
            return {"enabled": False, "configured": bool(key), "active": False, "status": "disabled"}
        if not key:
            return {"enabled": True, "configured": False, "active": False, "status": "enabled_no_key"}
        return {"enabled": True, "configured": True, "active": active, "status": "active"}

    return {
        "coinglass": _row(dp.coinglass_enabled, cg_env, bool(cg_active)),
        "glassnode": _row(dp.glassnode_enabled, gn_env, bool(gn_active)),
        "fred": _row(dp.fred_enabled, fred_env, bool(fred_env) if dp.fred_enabled else False),
    }


def _mainnet_ccxt_future_exchange():
    return create_binance_exchange(
        api_key="",
        api_secret="",
        testnet=False,
        market_type="future",
    )


def _mainnet_ccxt_ohlcv(market_type: Literal["spot", "future"]) -> CcxtOHLCVSource:
    return CcxtOHLCVSource(
        create_binance_exchange(
            api_key="",
            api_secret="",
            testnet=False,
            market_type=market_type,
        )
    )


def _mainnet_ccxt_funding() -> CcxtFundingSource:
    return CcxtFundingSource(_mainnet_ccxt_future_exchange())


def _register_news(hub: MarketDataHub, settings: SigForgeSettings, *, data_dir: str | None = None) -> None:
    archive = None
    if data_dir:
        from pathlib import Path

        from sigforge.layer1_data.news_archive import NewsArchive

        archive = NewsArchive(Path(data_dir) / "news_archive.db")

    def _wrap(source):
        return ArchivingNewsSource(source, archive) if archive is not None else source

    if settings.news_feeds:
        hub.register(
            FallbackDataSource(
                [_wrap(RssNewsSource(settings.news_feeds)), _wrap(PublicBinanceNewsSource())],
                source_id="fallback_news",
                data_kind=DataKind.NEWS,
            )
        )
    else:
        hub.register(
            FallbackDataSource(
                [_wrap(StaticNewsSource([])), _wrap(PublicBinanceNewsSource())],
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
    cg_key, gn_key = _effective_paid_provider_keys(
        providers,
        coinglass_api_key=coinglass_api_key,
        glassnode_api_key=glassnode_api_key,
    )
    fred_key = fred_api_key if providers.fred_enabled and fred_api_key else ""

    hub.register(
        MergedOnChainSource(
            coinglass_api_key=cg_key,
            glassnode_api_key=gn_key,
        )
    )

    if providers.derivatives_extra_enabled:
        deriv_sources = [BinanceDerivativesSource()]
        if cg_key:
            deriv_sources.insert(0, CoinglassDerivativesSource(cg_key))
        hub.register(
            FallbackDataSource(
                deriv_sources,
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
    data_dir: str | None = None,
) -> None:
    """Binance USDT-M mainnet: perp klines, depth, aggTrades, mark/funding, OI."""
    hub.register(
        FallbackDataSource(
            [
                PublicBinanceFuturesOHLCVSource(),
                PublicBinanceOHLCVSource(),
                _mainnet_ccxt_ohlcv("future"),
                _mainnet_ccxt_ohlcv("spot"),
            ],
            source_id="binance_futures_ohlcv",
            data_kind=DataKind.OHLCV,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceFuturesMarkSource(), _mainnet_ccxt_funding()],
            source_id="binance_futures_mark",
            data_kind=DataKind.FUNDING,
        )
    )
    hub.register(
        FallbackDataSource(
            [PublicBinanceOpenInterestSource(), CcxtOpenInterestSource(_mainnet_ccxt_future_exchange())],
            source_id="binance_futures_oi",
            data_kind=DataKind.OPEN_INTEREST,
        )
    )
    hub.register(PublicBinanceFuturesOrderBookSource())
    hub.register(PublicBinanceFuturesAggTradesSource())
    hub.register(FearGreedSource())
    _register_news(hub, settings, data_dir=data_dir)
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
    data_dir: str | None = None,
) -> None:
    hub.register(
        FallbackDataSource(
            [
                PublicBinanceOHLCVSource(),
                _mainnet_ccxt_ohlcv("spot"),
                _mainnet_ccxt_ohlcv("future"),
            ],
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
    _register_news(hub, settings, data_dir=data_dir)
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
    data_dir: str | None = None,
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
            data_dir=data_dir,
        )
    else:
        register_binance_spot_sources(
            hub,
            settings,
            coinglass_api_key=key,
            glassnode_api_key=gn_key,
            fred_api_key=fred_key,
            data_dir=data_dir,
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
