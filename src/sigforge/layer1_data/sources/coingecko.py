from __future__ import annotations

import asyncio
from typing import Any

import requests

from sigforge.layer1_data.models import DataKind, DataQuery

_SYMBOL_MAP = {
    "BTC/USDT": "bitcoin",
    "ETH/USDT": "ethereum",
    "SOL/USDT": "solana",
    "BNB/USDT": "binancecoin",
    "XRP/USDT": "ripple",
}


class CoinGeckoOHLCVSource:
    """Public CoinGecko OHLC — fallback when Binance returns HTTP 451."""

    source_id = "coingecko_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(self, *, base_url: str = "https://api.coingecko.com/api/v3") -> None:
        self._base = base_url.rstrip("/")

    def _coin_id(self, symbol: str) -> str | None:
        if symbol in _SYMBOL_MAP:
            return _SYMBOL_MAP[symbol]
        base = symbol.split("/")[0].upper()
        for pair, cid in _SYMBOL_MAP.items():
            if pair.startswith(base + "/"):
                return cid
        return None

    async def fetch(self, query: DataQuery) -> list[dict[str, Any]]:
        coin_id = self._coin_id(query.symbol)
        if not coin_id:
            return []
        days = max(1, min(query.limit // 24 + 1, 30))

        def _get():
            url = f"{self._base}/coins/{coin_id}/ohlc"
            resp = requests.get(url, params={"vs_currency": "usd", "days": days}, timeout=20)
            resp.raise_for_status()
            return resp.json()

        try:
            raw = await asyncio.to_thread(_get)
        except Exception:  # noqa: BLE001
            return []

        bars: list[dict[str, Any]] = []
        for row in raw[-query.limit :]:
            ts, o, h, l, c = row
            bars.append(
                {
                    "timestamp": int(ts),
                    "open": float(o),
                    "high": float(h),
                    "low": float(l),
                    "close": float(c),
                    "volume": 0.0,
                }
            )
        return bars
