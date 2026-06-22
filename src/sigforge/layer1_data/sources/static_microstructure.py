from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery


class StaticOrderBookSource:
    source_id = "static_orderbook"
    data_kind = DataKind.ORDERBOOK

    def __init__(
        self,
        *,
        best_bid: float = 42000.0,
        best_ask: float = 42010.0,
        imbalance: float = 0.05,
    ) -> None:
        self._best_bid = best_bid
        self._best_ask = best_ask
        self._imbalance = imbalance

    async def fetch(self, query: DataQuery) -> dict:
        del query
        spread = self._best_ask - self._best_bid
        mid = (self._best_bid + self._best_ask) / 2
        return {
            "bids": [[self._best_bid, 2.0]],
            "asks": [[self._best_ask, 1.8]],
            "bid_depth_notional": self._best_bid * 2.0,
            "ask_depth_notional": self._best_ask * 1.8,
            "imbalance": self._imbalance,
            "spread_bps": (spread / mid * 10000) if mid else 0.0,
            "best_bid": self._best_bid,
            "best_ask": self._best_ask,
            "depth_levels": 1,
            "source": self.source_id,
        }


class StaticOrderFlowSource:
    source_id = "static_orderflow"
    data_kind = DataKind.TICK

    def __init__(
        self,
        *,
        buy_volume: float = 120.0,
        sell_volume: float = 95.0,
        trade_count: int = 50,
    ) -> None:
        self._buy = buy_volume
        self._sell = sell_volume
        self._count = trade_count

    async def fetch(self, query: DataQuery) -> dict:
        del query
        return {
            "buy_volume": self._buy,
            "sell_volume": self._sell,
            "cvd": self._buy - self._sell,
            "trade_count": self._count,
            "window_trades": self._count,
            "source": self.source_id,
        }
