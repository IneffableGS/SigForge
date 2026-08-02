from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.application.symbols.registry import SymbolRegistry
from sigforge.layer0_universe.service import UniverseService

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


def symbol_registry_for(app: SigForgeApp) -> SymbolRegistry:
    settings = app.settings
    u = settings.universe if settings else None
    data_dir = app.data_dir
    markets_rel = u.storage.markets_cache if u else "markets_cache.json"
    markets_path = Path(markets_rel)
    if not markets_path.is_absolute():
        markets_path = data_dir / markets_rel
    return SymbolRegistry(
        watchlist=list(settings.symbols) if settings else ["BTC/USDT"],
        favorites_path=data_dir / "watchlist.json",
        markets_cache_path=markets_path,
        exchange=u.exchange if u else (settings.exchange if settings else "binance"),
        market_type=u.market_type if u else "swap",
        quote=u.quote if u else "USDT",
    )


def universe_service_for(app: SigForgeApp) -> UniverseService:
    return UniverseService(app.settings, app.data_dir, registry=symbol_registry_for(app))
