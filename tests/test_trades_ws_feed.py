"""Sprint 3C Commit 1: Binance Futures aggTrade WS feed (deterministic)."""

from __future__ import annotations

import asyncio
import json

from sigforge.layer1_data.sources.trades.binance_ws import (
    _consume_stream,
    agg_trade_url,
    ensure_binance_trades_listener,
    parse_agg_trade_message,
    stop_binance_trades_listener,
)


def _trade_msg(ts: int, price: str, qty: str, maker: bool, agg_id: int = 1) -> str:
    return json.dumps(
        {
            "e": "aggTrade",
            "E": ts,
            "s": "BTCUSDT",
            "a": agg_id,
            "p": price,
            "q": qty,
            "f": 1,
            "l": 2,
            "T": ts,
            "m": maker,
        }
    )


class _FakeWS:
    def __init__(self, messages: list[str]) -> None:
        self._msgs = list(messages)

    async def recv(self) -> str:
        if not self._msgs:
            raise asyncio.CancelledError()
        return self._msgs.pop(0)

    async def close(self) -> None:
        pass


def test_agg_trade_url() -> None:
    assert agg_trade_url("BTC/USDT").endswith("btcusdt@aggTrade")


def test_parse_valid_trade() -> None:
    tick = parse_agg_trade_message(_trade_msg(1000, "65000.5", "0.5", maker=False, agg_id=7))
    assert tick is not None
    assert tick.symbol == "BTCUSDT"
    assert tick.ts_ms == 1000
    assert tick.price == 65000.5
    assert tick.qty == 0.5
    assert tick.is_buyer_maker is False  # aggressor buy -> CVD positive
    assert tick.agg_trade_id == 7


def test_parse_dirty_messages() -> None:
    assert parse_agg_trade_message("not-json") is None
    assert parse_agg_trade_message(json.dumps({})) is None
    assert parse_agg_trade_message(json.dumps({"s": "BTCUSDT"})) is None
    assert parse_agg_trade_message(json.dumps({"s": "BTCUSDT", "p": "x", "q": "1", "m": False})) is None
    assert parse_agg_trade_message(json.dumps({"s": "BTCUSDT", "p": "0", "q": "1", "m": False})) is None


def test_backpressure_queue_drops_oldest() -> None:
    from sigforge.layer1_data.sources.trades.binance_ws import _DropOldestQueue

    q = _DropOldestQueue(3)
    for i in range(20):
        q.put_nowait(i)
    assert q.qsize() == 3
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    assert out == [17, 18, 19]


async def test_consume_delivers_parsed_and_skips_dirty() -> None:
    delivered: list = []

    async def handler(tick) -> None:
        delivered.append(tick)

    async def connect(url: str):
        return _FakeWS(
            [
                "bad-json",
                json.dumps({}),
                _trade_msg(1, "100", "1", maker=False),
                _trade_msg(2, "101", "1", maker=True),
            ]
        )

    task = asyncio.create_task(
        _consume_stream(
            handler, url="wss://fake", connect=connect, max_queue_size=10, backoff_initial=0.01
        )
    )
    done, _ = await asyncio.wait({task}, timeout=5)
    assert task in done
    assert [t.ts_ms for t in delivered] == [1, 2]


async def test_reconnect_after_failure() -> None:
    attempts = {"n": 0}
    delivered: list = []

    async def handler(tick) -> None:
        delivered.append(tick)

    async def connect(url: str):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("boom")
        return _FakeWS([_trade_msg(9, "100", "1", maker=False)])

    task = asyncio.create_task(
        _consume_stream(
            handler, url="wss://fake", connect=connect, max_queue_size=10, backoff_initial=0.01
        )
    )
    done, _ = await asyncio.wait({task}, timeout=5)
    assert task in done
    assert attempts["n"] >= 2
    assert [t.ts_ms for t in delivered] == [9]


async def test_ensure_listener_singleton_and_stop() -> None:
    delivered: list = []

    async def handler(tick) -> None:
        delivered.append(tick)

    async def connect(url: str):
        return _FakeWS([_trade_msg(1, "100", "1", maker=False), _trade_msg(2, "101", "1", maker=True)])

    started1 = ensure_binance_trades_listener(
        handler, stream_urls=("wss://fake",), connect=connect, key="commit1"
    )
    started2 = ensure_binance_trades_listener(
        handler, stream_urls=("wss://fake",), connect=connect, key="commit1"
    )
    assert started1["wss://fake"] is started2["wss://fake"]
    for _ in range(100):
        if len(delivered) >= 2:
            break
        await asyncio.sleep(0.01)
    stop_binance_trades_listener(key="commit1")
    await asyncio.sleep(0.05)
    assert [t.ts_ms for t in delivered] == [1, 2]


def test_trades_feed_settings_defaults() -> None:
    from sigforge.core.config.settings import DataProvidersSettings

    cfg = DataProvidersSettings()
    assert cfg.trades_feed.enabled is True
    assert cfg.trades_feed.ws_autostart is True
