"""Binance USDT-M WebSocket routes (verified live 2026-10-24).

aggTrade and forceOrder are served only under /market; the legacy /ws and
/stream paths still accept the connection but never deliver a message, so a
wrong route fails silently. bookTicker and depth are served under /public.
"""

from sigforge.layer1_data.sources.liquidation import binance_ws as liquidation_ws
from sigforge.layer1_data.sources.orderbook import binance_ws as orderbook_ws
from sigforge.layer1_data.sources.trades import binance_ws as trades_ws
from sigforge.layer1_data.stream_accumulation import stream_urls


def test_force_order_uses_the_market_route():
    assert liquidation_ws.BINANCE_FORCE_ORDER_WS == "wss://fstream.binance.com/market/ws/!forceOrder@arr"


def test_agg_trades_use_the_market_route():
    assert trades_ws.FSTREAM_WS_BASE == "wss://fstream.binance.com/market/ws/"


def test_depth_uses_the_public_route():
    assert orderbook_ws.FSTREAM_WS_BASE == "wss://fstream.binance.com/public/ws/"


def test_stream_accumulation_splits_public_and_market_routes():
    urls = stream_urls(["BTCUSDT"])
    assert urls["book"] == "wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker"
    assert urls["trade"] == "wss://fstream.binance.com/market/stream?streams=btcusdt@aggTrade"
