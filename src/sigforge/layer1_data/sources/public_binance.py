from __future__ import annotations

import asyncio

from sigforge.layer1_data.http_client import market_data_http_client
from sigforge.layer1_data.models import DataKind, DataQuery

_INTERVAL_MAP = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}

FAPI_BASE = "https://fapi.binance.com"
SPOT_BASE = "https://api.binance.com"
# Public market-data mirror; reachable when api.binance.com returns HTTP 451 (geo-restricted).
SPOT_VISION_BASE = "https://data-api.binance.vision"


def _futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "").upper()


def _parse_futures_klines(raw: list) -> list[dict]:
    rows = []
    for row in raw:
        rows.append(
            {
                "timestamp": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
                "quote_volume": float(row[7]),
                "taker_buy_volume": float(row[9]),
                "trade_count": int(row[8]),
                "is_closed": True,
            }
        )
    return rows


class PublicBinanceFuturesOHLCVSource:
    """Binance USDT-M perpetual klines (mainnet, no API key)."""

    source_id = "binance_futures_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(self, base_url: str = FAPI_BASE) -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> list[dict]:
        symbol = _futures_symbol(query.symbol)
        interval = _INTERVAL_MAP.get(query.timeframe or "1h", "1h")
        url = f"{self._base_url}/fapi/v1/klines"
        params = {"symbol": symbol, "interval": interval, "limit": query.limit}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return _parse_futures_klines(resp.json())


class PublicBinanceOHLCVSource:
    """Binance spot klines — optional reference only."""

    source_id = "binance_spot_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(self, base_url: str = SPOT_BASE) -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> list[dict]:
        symbol = _futures_symbol(query.symbol)
        interval = _INTERVAL_MAP.get(query.timeframe or "1h", "1h")
        url = f"{self._base_url}/api/v3/klines"
        params = {"symbol": symbol, "interval": interval, "limit": query.limit}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            raw = resp.json()
        return [
            {
                "timestamp": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            for row in raw
        ]


class PublicBinanceVisionOHLCVSource(PublicBinanceOHLCVSource):
    """Binance spot klines via data-api.binance.vision (no API key, geo-restriction fallback)."""

    source_id = "binance_vision_spot_ohlcv"

    def __init__(self, base_url: str = SPOT_VISION_BASE) -> None:
        super().__init__(base_url=base_url)


class PublicBinanceFuturesMarkSource:
    """Mark price, index price, and funding from premiumIndex."""

    source_id = "binance_futures_mark"
    data_kind = DataKind.FUNDING

    def __init__(self, base_url: str = FAPI_BASE) -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        url = f"{self._base_url}/fapi/v1/premiumIndex"
        params = {"symbol": _futures_symbol(query.symbol)}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        return {
            "funding_rate": float(data.get("lastFundingRate", 0.0)),
            "mark_price": float(data.get("markPrice", 0.0)),
            "index_price": float(data.get("indexPrice", 0.0)),
        }


class PublicBinanceOpenInterestSource:
    source_id = "binance_futures_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    def __init__(self, base_url: str = FAPI_BASE) -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        url = f"{self._base_url}/fapi/v1/openInterest"
        params = {"symbol": _futures_symbol(query.symbol)}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        return {"open_interest": float(data.get("openInterest", 0.0))}


class PublicBinanceFuturesOrderBookSource:
    """USDT-M order book depth + imbalance metrics."""

    source_id = "binance_futures_orderbook"
    data_kind = DataKind.ORDERBOOK

    def __init__(self, base_url: str = FAPI_BASE) -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict:
        symbol = _futures_symbol(query.symbol)
        limit = min(max(query.limit, 5), 100)
        url = f"{self._base_url}/fapi/v1/depth"
        params = {"symbol": symbol, "limit": limit}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        bids = [[float(p), float(q)] for p, q in data.get("bids", [])]
        asks = [[float(p), float(q)] for p, q in data.get("asks", [])]
        bid_notional = sum(p * q for p, q in bids)
        ask_notional = sum(p * q for p, q in asks)
        total = bid_notional + ask_notional
        imbalance = (bid_notional - ask_notional) / total if total else 0.0
        best_bid = bids[0][0] if bids else 0.0
        best_ask = asks[0][0] if asks else 0.0
        mid = (best_bid + best_ask) / 2 if best_bid and best_ask else 0.0
        spread_bps = ((best_ask - best_bid) / mid * 10000) if mid else 0.0

        return {
            "bids": bids,
            "asks": asks,
            "bid_depth_notional": bid_notional,
            "ask_depth_notional": ask_notional,
            "imbalance": imbalance,
            "spread_bps": spread_bps,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "depth_levels": limit,
            "source": self.source_id,
        }


class PublicBinanceFuturesAggTradesSource:
    """Recent aggTrades summarized into buy/sell volume, CVD and whale stats."""

    source_id = "binance_futures_aggtrades"
    data_kind = DataKind.TICK

    def __init__(
        self,
        base_url: str = FAPI_BASE,
        *,
        whale_threshold_usdt: float = 100_000.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        if whale_threshold_usdt <= 0:
            raise ValueError("whale_threshold_usdt must be positive")
        self._whale_threshold_usdt = float(whale_threshold_usdt)

    async def fetch(self, query: DataQuery) -> dict:
        symbol = _futures_symbol(query.symbol)
        limit = min(max(query.limit, 10), 1000)
        url = f"{self._base_url}/fapi/v1/aggTrades"
        params = {"symbol": symbol, "limit": limit}
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            trades = resp.json()

        buy_vol = 0.0
        sell_vol = 0.0
        buy_notional = 0.0
        sell_notional = 0.0
        whale_buy_notional = 0.0
        whale_sell_notional = 0.0
        whale_count = 0
        for t in trades:
            qty = float(t.get("q", 0))
            price = float(t.get("p", 0))
            notional = qty * price
            if t.get("m"):
                sell_vol += qty
                sell_notional += notional
            else:
                buy_vol += qty
                buy_notional += notional
            if notional >= self._whale_threshold_usdt:
                whale_count += 1
                if t.get("m"):
                    whale_sell_notional += notional
                else:
                    whale_buy_notional += notional

        total_whale = whale_buy_notional + whale_sell_notional

        return {
            "buy_volume": buy_vol,
            "sell_volume": sell_vol,
            "cvd": buy_vol - sell_vol,
            "taker_buy_notional": buy_notional,
            "taker_sell_notional": sell_notional,
            "trade_count": len(trades),
            "whale_threshold_usdt": self._whale_threshold_usdt,
            "whale_trade_count": whale_count,
            "whale_buy_notional": whale_buy_notional,
            "whale_sell_notional": whale_sell_notional,
            "whale_cvd": whale_buy_notional - whale_sell_notional,
            "whale_imbalance": (
                (whale_buy_notional - whale_sell_notional) / total_whale
                if total_whale > 0
                else 0.0
            ),
            "window_trades": limit,
            "source": self.source_id,
        }

