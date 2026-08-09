"""Sprint 3A Commit 1: realtime orderbook WS feed — deterministic, no network."""

from __future__ import annotations

import asyncio
import json

import pytest

from sigforge.layer1_data.sources.orderbook.binance_ws import (
    _consume_stream,
    diff_depth_url,
    ensure_binance_orderbook_listener,
    parse_diff_depth_message,
    stop_binance_orderbook_listener,
)


def _diff_msg(event_ts: int) -> str:
    return json.dumps(
        {
            "e": "depthUpdate",
            "E": event_ts,
            "s": "BTCUSDT",
            "U": event_ts,
            "u": event_ts + 1,
            "b": [["100.0", "3.0"]],
            "a": [["100.5", "1.5"]],
        }
    )


class _FakeWS:
    def __init__(self, messages: list[str]) -> None:
        self._msgs = list(messages)
        self.closed = False

    async def recv(self) -> str:
        if not self._msgs:
            raise asyncio.CancelledError()
        return self._msgs.pop(0)

    async def close(self) -> None:
        self.closed = True


def test_diff_depth_url() -> None:
    assert diff_depth_url("BTC/USDT").endswith("btcusdt@diffDepth@100ms")


def test_parse_valid_diff() -> None:
    diff = parse_diff_depth_message(_diff_msg(1690000000000))
    assert diff is not None
    assert diff.symbol == "BTCUSDT"
    assert diff.event_ts_ms == 1690000000000
    assert diff.bids == ((100.0, 3.0),)
    assert diff.asks == ((100.5, 1.5),)


def test_parse_dirty_messages() -> None:
    assert parse_diff_depth_message("not-json") is None
    assert parse_diff_depth_message(json.dumps({})) is None
    assert parse_diff_depth_message(json.dumps({"s": "BTCUSDT", "b": [], "a": []})) is None
    assert (
        parse_diff_depth_message(
            json.dumps({"s": "BTCUSDT", "b": [["x", "y"]], "a": [["x", "y"]]})
        )
        is None
    )


async def test_consume_delivers_parsed_and_skips_dirty() -> None:
    delivered: list = []

    async def handler(diff) -> None:
        delivered.append(diff)

    async def connect(url: str):
        return _FakeWS(
            [
                "bad-json",
                json.dumps({}),
                _diff_msg(1),
                _diff_msg(2),
            ]
        )

    task = asyncio.create_task(
        _consume_stream(
            handler,
            url="wss://fake",
            connect=connect,
            max_queue_size=10,
            backoff_initial=0.01,
        )
    )
    done, _ = await asyncio.wait({task}, timeout=5)
    assert task in done
    assert [d.event_ts_ms for d in delivered] == [1, 2]


async def test_reconnect_after_failure() -> None:
    attempts = {"n": 0}
    delivered: list = []

    async def handler(diff) -> None:
        delivered.append(diff)

    async def connect(url: str):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("boom")
        return _FakeWS([_diff_msg(7)])

    task = asyncio.create_task(
        _consume_stream(
            handler,
            url="wss://fake",
            connect=connect,
            max_queue_size=10,
            backoff_initial=0.01,
        )
    )
    done, _ = await asyncio.wait({task}, timeout=5)
    assert task in done
    assert attempts["n"] >= 2
    assert [d.event_ts_ms for d in delivered] == [7]


def test_backpressure_queue_drops_oldest() -> None:
    from sigforge.layer1_data.sources.orderbook.binance_ws import _DropOldestQueue

    q = _DropOldestQueue(5)
    for i in range(50):
        q.put_nowait(i)
    assert q.qsize() == 5
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    assert out == [45, 46, 47, 48, 49]


async def test_ensure_listener_singleton_and_stop() -> None:
    delivered: list = []

    async def handler(diff) -> None:
        delivered.append(diff)

    async def connect(url: str):
        return _FakeWS([_diff_msg(1), _diff_msg(2)])

    started1 = ensure_binance_orderbook_listener(
        handler, stream_urls=("wss://fake",), connect=connect, key="commit1"
    )
    started2 = ensure_binance_orderbook_listener(
        handler, stream_urls=("wss://fake",), connect=connect, key="commit1"
    )
    assert started1["wss://fake"] is started2["wss://fake"]

    for _ in range(100):
        if len(delivered) >= 2:
            break
        await asyncio.sleep(0.01)
    stop_binance_orderbook_listener(key="commit1")
    await asyncio.sleep(0.05)
    assert [d.event_ts_ms for d in delivered] == [1, 2]


def test_orderbook_feed_settings_defaults() -> None:
    from sigforge.core.config.settings import DataProvidersSettings

    cfg = DataProvidersSettings()
    assert cfg.orderbook_feed.enabled is True
    assert cfg.orderbook_feed.ws_autostart is True
    assert cfg.orderbook_feed.max_queue_size >= 10
