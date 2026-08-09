"""Sprint 3C Commit 2: trades timeseries store + isolation + feed wiring."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer1_data.sources.trades.binance_ws import TradeTick
from sigforge.layer1_data.sources.trades.timeseries_store import TradeTimeseriesStore
from sigforge.layer1_data.sources.trades.wiring import (
    ensure_trades_feed_started,
    wire_trades_feed,
)


def _settings(*, enabled: bool = True, autostart: bool = True):
    return SimpleNamespace(
        data_providers=SimpleNamespace(
            trades_feed=SimpleNamespace(
                enabled=enabled,
                ws_autostart=autostart,
                max_queue_size=50,
                window_sec=60,
                symbols=["BTC/USDT"],
            )
        )
    )


def _tick(ts: int, qty: float, maker: bool) -> TradeTick:
    return TradeTick(
        symbol="BTCUSDT",
        ts_ms=ts,
        price=100.0,
        qty=qty,
        is_buyer_maker=maker,
        agg_trade_id=ts,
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


def _agg_msg(ts: int, qty: float, maker: bool) -> str:
    return json.dumps(
        {
            "e": "aggTrade",
            "E": ts,
            "s": "BTCUSDT",
            "a": ts,
            "p": "100",
            "q": str(qty),
            "f": 1,
            "l": 2,
            "T": ts,
            "m": maker,
        }
    )


def test_store_roundtrip_and_cvd_series(tmp_path) -> None:
    store = TradeTimeseriesStore(tmp_path / "trades.db")
    store.record_tick(_tick(1000, 3.0, maker=False))  # buy
    store.record_tick(_tick(2000, 1.0, maker=True))  # sell
    store.record_tick(_tick(3000, 2.0, maker=False))  # buy

    ticks = store.recent_ticks("BTCUSDT", window_sec=60, now_ms=5000)
    assert len(ticks) == 3
    series = store.cvd_series("BTCUSDT", window_sec=60, now_ms=5000)
    assert [s["cvd"] for s in series] == [3.0, 2.0, 4.0]
    assert store.prune(keep_sec=1, now_ms=5000) >= 1
    assert store.recent_ticks("BTCUSDT", window_sec=60, now_ms=5000) == []


def test_wire_store_is_profile_isolated(monkeypatch, tmp_path) -> None:
    canonical_root = tmp_path / "repo"
    (canonical_root / "data").mkdir(parents=True)
    monkeypatch.chdir(canonical_root)

    profile_dir = tmp_path / "profile"
    store = wire_trades_feed(_settings(), profile_dir, start_listener=False)
    assert store.path == profile_dir / "trades_timeseries.db"
    assert store.path.exists()
    assert not (canonical_root / "data" / "trades_timeseries.db").exists()


async def test_wire_feed_records_ticks_via_fake_ws(tmp_path) -> None:
    async def connect(url: str):
        return _FakeWS([_agg_msg(100, 3.0, False), _agg_msg(200, 1.0, True)])

    store = TradeTimeseriesStore(tmp_path / "trades.db")
    tasks = ensure_trades_feed_started(store, _settings(), connect=connect, key="test")
    assert len(tasks) == 1
    for _ in range(100):
        if len(store.recent_ticks("BTCUSDT", window_sec=60, now_ms=10_000)) >= 2:
            break
        await asyncio.sleep(0.01)
    from sigforge.layer1_data.sources.trades.binance_ws import (
        stop_binance_trades_listener,
    )

    stop_binance_trades_listener(key="test")
    await asyncio.sleep(0.05)
    series = store.cvd_series("BTCUSDT", window_sec=60, now_ms=10_000)
    assert series[-1]["cvd"] == 2.0


def test_wire_disabled_starts_no_listener(tmp_path) -> None:
    store = TradeTimeseriesStore(tmp_path / "trades.db")
    tasks = ensure_trades_feed_started(
        store, _settings(enabled=False), connect=lambda url: _FakeWS([]), key="off"
    )
    assert tasks == {}
