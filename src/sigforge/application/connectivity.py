from __future__ import annotations

from typing import Any, Literal

from sigforge.core.config.settings import EnvSettings, SigForgeSettings, load_env_settings, load_sigforge_settings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.registry import attach_cache, register_ccxt_sources


def _probe_environment_metadata(
    environment: Any,
    credential_provider: Any,
) -> dict[str, Any]:
    """Build probe metadata for an explicit environment (no secret leak)."""
    from sigforge.core.config.binance_env import BinanceEnvironmentProfile

    profile = BinanceEnvironmentProfile.for_environment(environment)
    source = ""
    fingerprint = ""
    if credential_provider is not None:
        try:
            creds = credential_provider.get_credentials(environment)
            source = creds.source
            fingerprint = creds.fingerprint
        except Exception:  # noqa: BLE001
            source = ""
    return {
        "environment": getattr(environment, "value", str(environment)),
        "endpoint": profile.endpoint,
        "credential_source": source,
        "credential_fingerprint": fingerprint,
    }


async def probe_testnet_connectivity(
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    *,
    symbol: str = "BTC/USDT",
    environment: Any = None,
    credential_provider: Any = None,
) -> dict[str, Any]:
    """Verify API keys and ccxt public/private endpoints."""
    if environment is not None:
        from sigforge.application.factory import resolve_environment_credentials

        env, _ = resolve_environment_credentials(
            environment,
            env,
            credential_provider=credential_provider,
        )
        meta = _probe_environment_metadata(environment, credential_provider)
    else:
        env = env or load_env_settings()
        meta = {}
    settings = settings or load_sigforge_settings()
    if not env.is_configured:
        return {**meta, "ok": False, "error": "BINANCE_API_KEY / BINANCE_API_SECRET 未配置"}

    hub = MarketDataHub()
    spot, future = register_ccxt_sources(hub, env, settings)
    del spot, future

    try:
        snapshot = await hub.get_snapshot(
            SnapshotQuery(symbol=symbol, timeframe=settings.default_timeframe, ohlcv_limit=10),
            publish=False,
        )
    except Exception as exc:
        return {**meta, "ok": False, "error": f"MarketDataHub 拉取失败: {exc}"}

    return {
        **meta,
        "ok": True,
        "symbol": symbol,
        "ohlcv_bars": len(snapshot.ohlcv),
        "last_close": snapshot.ohlcv[-1].close if snapshot.ohlcv else None,
        "funding_rate": snapshot.funding_rate,
        "open_interest": snapshot.open_interest,
        "fear_greed_index": snapshot.fear_greed_index,
        "testnet": settings.testnet and env.testnet,
    }


async def probe_mainnet_market_data(
    settings: SigForgeSettings | None = None,
    *,
    symbol: str = "BTC/USDT",
) -> dict[str, Any]:
    """Probe mainnet OHLCV for analyze/train paths (same hub as sig-forge analyze)."""
    from sigforge.application.factory import build_app
    from sigforge.layer1_data.snapshot_guard import (
        InsufficientMarketDataError,
        resolve_min_ohlcv_bars,
    )

    settings = settings or load_sigforge_settings()
    app = build_app("paper", with_execution=False)
    min_bars = resolve_min_ohlcv_bars(settings)
    query = SnapshotQuery(
        symbol=symbol,
        timeframe=settings.default_timeframe,
        market_type=settings.market_type,
        ohlcv_limit=settings.ohlcv_limit,
    )
    try:
        snapshot = await app.hub.get_snapshot(
            query,
            publish=False,
            require_min_bars=min_bars,
        )
    except InsufficientMarketDataError as exc:
        ohlcv_meta = exc.details.get("ohlcv_meta") or {}
        return {
            "ok": False,
            "symbol": symbol,
            "ohlcv_bars": exc.ohlcv_bars,
            "min_bars": min_bars,
            "error": str(exc),
            "ohlcv_source": ohlcv_meta.get("source"),
            "fallback_errors": ohlcv_meta.get("fallback_errors"),
            "data_market_mode": app.data_market_mode,
        }

    sources = snapshot.metadata.get("sources") or {}
    ohlcv_meta = sources.get("ohlcv") if isinstance(sources, dict) else {}
    if not isinstance(ohlcv_meta, dict):
        ohlcv_meta = {}
    return {
        "ok": True,
        "symbol": symbol,
        "ohlcv_bars": len(snapshot.ohlcv),
        "min_bars": min_bars,
        "last_close": snapshot.ohlcv[-1].close if snapshot.ohlcv else None,
        "funding_rate": snapshot.funding_rate,
        "open_interest": snapshot.open_interest,
        "fear_greed_index": snapshot.fear_greed_index,
        "ohlcv_source": ohlcv_meta.get("source"),
        "fallback_errors": ohlcv_meta.get("fallback_errors"),
        "data_market_mode": app.data_market_mode,
    }
