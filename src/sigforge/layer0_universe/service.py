from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Protocol

logger = logging.getLogger(__name__)



class SymbolRegistry(Protocol):
    """What the universe needs from ``application.symbols.registry.SymbolRegistry``
    (structural, so layer0 does not import application - OI-13)."""

    def write_markets_cache(self, markets: Any) -> Any: ...

    def read_markets_cache(self) -> Any: ...

    def list_symbols(self) -> list[str]: ...

MarketType = Literal["swap", "spot"]


class UniverseService:
    """Refresh, filter, and resolve tradable symbol universes per exchange."""

    def __init__(
        self,
        settings,
        data_dir: Path,
        *,
        registry: SymbolRegistry | None = None,
    ) -> None:
        from sigforge.core.config.settings import SigForgeSettings

        self._settings: SigForgeSettings = settings
        self._data_dir = Path(data_dir)
        self._universe = settings.universe
        self._registry = registry

    def _storage_path(self, rel: str) -> Path:
        p = Path(rel)
        if p.is_absolute():
            return p
        return self._data_dir / rel

    def markets_cache_path(self) -> Path:
        return self._storage_path(self._universe.storage.markets_cache)

    def ticker_cache_path(self) -> Path:
        return self._storage_path(self._universe.storage.ticker_cache)

    def ticker_volumes(self) -> dict[str, float]:
        return self._read_ticker_cache()

    def _read_ticker_cache(self) -> dict[str, float]:
        path = self.ticker_cache_path()
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            volumes = data.get("volumes") or {}
            return {str(k): float(v) for k, v in volumes.items()}
        except (json.JSONDecodeError, TypeError, ValueError):
            return {}

    def _write_ticker_cache(self, volumes: dict[str, float]) -> None:
        path = self.ticker_cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "cached_at": datetime.now(timezone.utc).isoformat(),
                    "volumes": volumes,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def _fetch_exchange(self):
        from sigforge.core.exchange.ccxt_factory import create_market_data_exchange
        from sigforge.layer0_universe.exchanges import resolve_ccxt_market_type

        ccxt_type = resolve_ccxt_market_type(self._universe.exchange, self._universe.market_type)
        return create_market_data_exchange(
            self._universe.exchange,
            market_type=ccxt_type,  # type: ignore[arg-type]
            testnet=False,
        )

    def _raw_market_symbols(self, markets: dict) -> list[str]:
        quote = self._universe.quote.upper()
        want_swap = self._universe.market_type == "swap"
        symbols: list[str] = []
        for sym, m in markets.items():
            if m.get("quote", "").upper() != quote:
                continue
            if not m.get("active", True):
                continue
            if want_swap:
                if not (m.get("swap") or m.get("linear") or m.get("future")):
                    continue
            else:
                if m.get("swap") or m.get("future"):
                    continue
            symbols.append(sym)
        return sorted(set(symbols))

    def refresh(self, *, fetch_tickers: bool = True) -> list[str]:
        from sigforge.layer0_universe.filters import apply_universe_filters

        ex = self._fetch_exchange()
        markets = ex.load_markets()
        raw = self._raw_market_symbols(markets)

        listing_dates: dict[str, float] = {}
        for sym in raw:
            info = (markets.get(sym) or {}).get("info") or {}
            onboard = info.get("onboardDate")
            if onboard is not None:
                try:
                    listing_dates[sym] = float(onboard)
                except (TypeError, ValueError):
                    continue

        volumes: dict[str, float] = {}
        if fetch_tickers:
            try:
                tickers = ex.fetch_tickers()
                for sym in raw:
                    t = tickers.get(sym) or {}
                    qv = t.get("quoteVolume")
                    if qv is None:
                        base_vol = t.get("baseVolume")
                        last = t.get("last") or t.get("close")
                        if base_vol is not None and last is not None:
                            qv = float(base_vol) * float(last)
                    if qv is not None:
                        volumes[sym] = float(qv)
            except Exception as exc:  # noqa: BLE001
                logger.warning("universe fetch_tickers failed: %s", exc)
                volumes = self._read_ticker_cache()

        filtered = apply_universe_filters(
            raw,
            filters=self._universe.filters,
            volumes=volumes or None,
            listing_dates=listing_dates or None,
        )

        mpath = self.markets_cache_path()
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(
            json.dumps(
                {
                    "cached_at": datetime.now(timezone.utc).isoformat(),
                    "exchange": self._universe.exchange,
                    "market_type": self._universe.market_type,
                "quote": self._universe.quote,
                "symbols": filtered,
                "raw_count": len(raw),
                "listing_dates": listing_dates,
            },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        if volumes:
            self._write_ticker_cache(volumes)

        if self._registry is not None:
            self._registry.write_markets_cache(filtered)

        logger.info(
            "universe refresh exchange=%s raw=%s filtered=%s",
            self._universe.exchange,
            len(raw),
            len(filtered),
        )
        return filtered

    def load_filtered_symbols(self) -> list[str]:
        from sigforge.layer0_universe.filters import apply_universe_filters

        path = self.markets_cache_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                syms = list(data.get("symbols") or [])
                if syms:
                    return syms
            except json.JSONDecodeError:
                pass
        if self._registry is not None:
            cached = self._registry.read_markets_cache()
            if cached:
                return apply_universe_filters(
                    cached,
                    filters=self._universe.filters,
                    volumes=self._read_ticker_cache() or None,
                )
        try:
            return self.refresh()
        except Exception as exc:  # noqa: BLE001
            logger.warning("universe refresh failed (%s); using settings.symbols fallback", exc)
            fallback = list(self._settings.symbols or [])
            if fallback:
                return fallback
            return []

    def resolve_symbols(self) -> list[str]:
        mode = self._universe.mode
        if mode == "single" and self._universe.symbol:
            return [self._universe.symbol]
        if mode == "watchlist":
            if self._registry is None:
                return list(self._settings.symbols)
            return self._registry.list_symbols()
        return self.load_filtered_symbols()

    def list_symbols(
        self,
        *,
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        mode: str | None = None,
    ):
        from sigforge.layer0_universe.schema import UniverseListResult

        mode = mode or self._universe.mode
        if mode == "single" and self._universe.symbol:
            pool = [self._universe.symbol]
        elif mode == "watchlist":
            pool = self._registry.list_symbols() if self._registry else list(self._settings.symbols)
        else:
            pool = self.load_filtered_symbols()

        q = search.strip().upper()
        if q:
            pool = [s for s in pool if q in s.upper()]

        total = len(pool)
        page = pool[offset : offset + limit]
        return UniverseListResult(
            symbols=page,
            total=total,
            limit=limit,
            offset=offset,
            mode=mode,
        )

    def stats(self):
        from sigforge.layer0_universe.schema import UniverseStats

        path = self.markets_cache_path()
        cached_at = None
        raw_count = 0
        filtered = self.load_filtered_symbols()
        volumes = self._read_ticker_cache()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                cached_at = data.get("cached_at")
                raw_count = int(data.get("raw_count") or 0)
            except (json.JSONDecodeError, TypeError, ValueError):
                pass
        vols = [volumes[s] for s in filtered if s in volumes]
        return UniverseStats(
            exchange=self._universe.exchange,
            market_type=self._universe.market_type,
            quote=self._universe.quote,
            mode=self._universe.mode,
            total_markets=raw_count or len(filtered),
            after_filters=len(filtered),
            min_volume_24h_usdt=min(vols) if vols else 0.0,
            max_volume_24h_usdt=max(vols) if vols else 0.0,
            cached_at=cached_at,
        )

    @staticmethod
    def exchanges_payload() -> dict[str, object]:
        from sigforge.layer0_universe.exchanges import list_enabled_exchanges

        return {"exchanges": list_enabled_exchanges()}
