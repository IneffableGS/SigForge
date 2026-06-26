from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)

MarketType = Literal["swap", "spot"]


class SymbolRegistry:
    def __init__(
        self,
        *,
        watchlist: list[str],
        favorites_path: Path,
        markets_cache_path: Path,
        exchange: str = "binance",
        market_type: MarketType = "swap",
        quote: str = "USDT",
    ) -> None:
        self._watchlist = list(watchlist)
        self._favorites_path = favorites_path
        self._markets_cache_path = markets_cache_path
        self._exchange = exchange.lower()
        self._market_type = market_type
        self._quote = quote.upper()

    def _load_favorites(self) -> list[str]:
        if not self._favorites_path.exists():
            return []
        data = json.loads(self._favorites_path.read_text(encoding="utf-8"))
        return list(data.get("favorites") or [])

    def _save_favorites(self, favorites: list[str]) -> None:
        self._favorites_path.parent.mkdir(parents=True, exist_ok=True)
        self._favorites_path.write_text(
            json.dumps({"favorites": favorites}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list_symbols(self) -> list[str]:
        seen: set[str] = set()
        merged: list[str] = []
        for sym in self._watchlist + self.favorites():
            if sym not in seen:
                seen.add(sym)
                merged.append(sym)
        return merged

    def favorites(self) -> list[str]:
        return self._load_favorites()

    def add_favorite(self, symbol: str) -> list[str]:
        favorites = self._load_favorites()
        if symbol not in favorites:
            favorites.append(symbol)
            self._save_favorites(favorites)
        return self.list_symbols()

    def remove_favorite(self, symbol: str) -> list[str]:
        favorites = [s for s in self._load_favorites() if s != symbol]
        self._save_favorites(favorites)
        return self.list_symbols()

    def fetch_markets(self, *, search: str = "", limit: int = 50) -> list[str]:
        cached = self.read_markets_cache()
        if cached:
            return self._filter_markets(cached, search=search, limit=limit)
        try:
            from sigforge.core.exchange.ccxt_factory import create_market_data_exchange
            from sigforge.layer0_universe.exchanges import resolve_ccxt_market_type

            ccxt_type = resolve_ccxt_market_type(self._exchange, self._market_type)
            ex = create_market_data_exchange(
                self._exchange,
                testnet=False,
                market_type=ccxt_type,  # type: ignore[arg-type]
            )
            markets = ex.load_markets()
            symbols = self._extract_symbols(markets)
            self.write_markets_cache(symbols)
            return self._filter_markets(symbols, search=search, limit=limit)
        except Exception as exc:  # noqa: BLE001
            logger.warning("markets fetch failed: %s", exc)
            return self._filter_markets(self.list_symbols(), search=search, limit=limit)

    def _extract_symbols(self, markets: dict) -> list[str]:
        want_swap = self._market_type == "swap"
        symbols: list[str] = []
        for sym, m in markets.items():
            if m.get("quote", "").upper() != self._quote:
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

    def read_markets_cache(self) -> list[str]:
        if not self._markets_cache_path.exists():
            return []
        try:
            data = json.loads(self._markets_cache_path.read_text(encoding="utf-8"))
            return list(data.get("symbols") or [])
        except json.JSONDecodeError:
            return []

    def write_markets_cache(self, symbols: list[str]) -> None:
        self._markets_cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._markets_cache_path.write_text(
            json.dumps({"symbols": symbols}, ensure_ascii=False),
            encoding="utf-8",
        )

    @staticmethod
    def _filter_markets(symbols: list[str], *, search: str, limit: int) -> list[str]:
        q = search.strip().upper()
        if q:
            symbols = [s for s in symbols if q in s.upper()]
        return symbols[:limit]
