"""Sprint 3A Commit 2: orderbook timeseries store + isolation + feed wiring."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer1_data.sources.orderbook.binance_ws import OrderbookDiff
from sigforge.layer1_data.sources.orderbook.timeseries_store import (
    OrderbookTimeseriesStore,
)
from sigforge.layer1_data.sources.orderbook.wiring import (
    ensure_orderbook_feed_started,
    wire_orderbook_feed,
)


def _settings(*, enabled: bool = True, autostart: bool = True, symbols=("BTC/USDT",)):
    return SimpleNamespace(
        data_providers=SimpleNamespace(
            orderbook_feed=SimpleNamespace(
                enabled=enabled,
                ws_autostart=autostart,
                max_queue_size=50,
                window_sec=60,
                symbols=list(symbols),
            )
        )
    )


def _diff(event_ts: int) -> OrderbookDiff:
    return OrderbookDiff(
        symbol="BTCUSDT",
        event_ts_ms=event_ts,
        first_update_id=event_ts,
        final_update_id=event_ts + 1,
        bids=((100.0, 3.0),),
        asks=((100.5, 1.5),),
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


def test_store_roundtrip_and_prune(tmp_path) -> None:
    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    store.record_snapshot(
        symbol="BTCUSDT",
        ts_ms=1000,
        best_bid=100.0,
        best_ask=100.5,
        bid_depth_notional=300.0,
        ask_depth_notional=150.0,
        spread_bps=5.0,
        imbalance=0.2,
        levels={"bids": [[100.0, 3.0]], "asks": [[100.5, 1.5]]},
    )
    store.record_diff(_diff(2000))

    snaps = store.recent_snapshots("BTCUSDT", window_sec=60, now_ms=5000)
    diffs = store.recent_diffs("BTCUSDT", window_sec=60, now_ms=5000)
    assert len(snaps) == 1
    assert snaps[0]["best_bid"] == 100.0
    assert len(diffs) == 1
    assert diffs[0].event_ts_ms == 2000

    assert store.prune(keep_sec=1, now_ms=5000) >= 1
    assert store.recent_diffs("BTCUSDT", window_sec=60, now_ms=5000) == []


def test_wire_store_is_profile_isolated(monkeypatch, tmp_path) -> None:
    canonical_root = tmp_path / "repo"
    (canonical_root / "data").mkdir(parents=True)
    monkeypatch.chdir(canonical_root)

    profile_dir = tmp_path / "profile"
    store = wire_orderbook_feed(_settings(), profile_dir, start_listener=False)

    assert store.path == profile_dir / "orderbook_timeseries.db"
    assert store.path.exists()
    assert not (canonical_root / "data" / "orderbook_timeseries.db").exists()


async def test_wire_feed_records_diffs_via_fake_ws(tmp_path) -> None:
    delivered: list = []

    async def connect(url: str):
        return _FakeWS(
            [
                json.dumps(
                    {
                        "e": "depthUpdate",
                        "E": 100,
                        "s": "BTCUSDT",
                        "U": 1,
                        "u": 2,
                        "b": [["100.0", "3.0"]],
                        "a": [["100.5", "1.5"]],
                    }
                )
            ]
        )

    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    tasks = ensure_orderbook_feed_started(
        store, _settings(), connect=connect, key="test"
    )
    assert len(tasks) == 1

    for _ in range(100):
        if store.recent_diffs("BTCUSDT", window_sec=60, now_ms=10_000):
            break
        await asyncio.sleep(0.01)
    from sigforge.layer1_data.sources.orderbook.binance_ws import (
        stop_binance_orderbook_listener,
    )

    stop_binance_orderbook_listener(key="test")
    await asyncio.sleep(0.05)
    assert len(store.recent_diffs("BTCUSDT", window_sec=60, now_ms=10_000)) == 1


def test_wire_disabled_starts_no_listener(tmp_path) -> None:
    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    tasks = ensure_orderbook_feed_started(
        store, _settings(enabled=False), connect=lambda url: _FakeWS([]), key="off"
    )
    assert tasks == {}
