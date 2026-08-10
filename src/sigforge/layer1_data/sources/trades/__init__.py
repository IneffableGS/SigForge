"""Realtime Binance Futures trades (aggTrade) feed (Sprint 3C)."""

from sigforge.layer1_data.sources.trades.binance_ws import (
    TradeTick,
    ensure_binance_trades_listener,
    parse_agg_trade_message,
    stop_binance_trades_listener,
)
from sigforge.layer1_data.sources.trades.timeseries_store import TradeTimeseriesStore
from sigforge.layer1_data.sources.trades.wiring import (
    ensure_trades_feed_started,
    wire_trades_feed,
)

__all__ = [
    "TradeTick",
    "TradeTimeseriesStore",
    "ensure_binance_trades_listener",
    "ensure_trades_feed_started",
    "parse_agg_trade_message",
    "stop_binance_trades_listener",
    "wire_trades_feed",
]
