"""Trades feed wiring (Sprint 3C Commit 2).

Mirrors the Sprint 3A orderbook wiring: registry creates the profile-isolated
store; the listener is lazy-started at the factor consumption point so app
builds stay network-free.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.trades.binance_ws import (
    ensure_binance_trades_listener,
)
from sigforge.layer1_data.sources.trades.timeseries_store import TradeTimeseriesStore


def wire_trades_feed(
    settings: Any,
    data_dir: str | Path,
    *,
    start_listener: bool = False,
    connect: Any | None = None,
    key: str = "futures",
) -> TradeTimeseriesStore:
    data_dir = Path(data_dir) if data_dir else Path("data")
    store = TradeTimeseriesStore(data_dir / "trades_timeseries.db")
    if start_listener:
        ensure_trades_feed_started(store, settings, connect=connect, key=key)
    return store


def ensure_trades_feed_started(
    store: TradeTimeseriesStore,
    settings: Any,
    *,
    connect: Any | None = None,
    key: str = "futures",
) -> dict[str, asyncio.Task]:
    feed = settings.data_providers.trades_feed
    if not (feed.enabled and feed.ws_autostart):
        return {}
    return ensure_binance_trades_listener(
        store.record_tick_async,
        symbols=tuple(feed.symbols),
        max_queue_size=feed.max_queue_size,
        connect=connect,
        key=key,
    )
