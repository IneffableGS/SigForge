"""Orderbook feed wiring (Sprint 3A Commit 2).

``wire_orderbook_feed`` creates the profile-isolated timeseries store (and
optionally starts the listener for deterministic tests). The real listener is
lazy-started at the factor consumption point (``ensure_orderbook_feed_started``)
to mirror the liquidation-feed pattern and keep app builds network-free.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.orderbook.binance_ws import (
    ensure_binance_orderbook_listener,
)
from sigforge.layer1_data.sources.orderbook.timeseries_store import (
    OrderbookTimeseriesStore,
)


def wire_orderbook_feed(
    settings: Any,
    data_dir: str | Path,
    *,
    start_listener: bool = False,
    connect: Any | None = None,
    key: str = "futures",
) -> OrderbookTimeseriesStore:
    """Create the profile-isolated orderbook timeseries store."""
    data_dir = Path(data_dir) if data_dir else Path("data")
    store = OrderbookTimeseriesStore(data_dir / "orderbook_timeseries.db")
    if start_listener:
        ensure_orderbook_feed_started(store, settings, connect=connect, key=key)
    return store


def ensure_orderbook_feed_started(
    store: OrderbookTimeseriesStore,
    settings: Any,
    *,
    connect: Any | None = None,
    key: str = "futures",
) -> dict[str, asyncio.Task]:
    """Start the diffDepth listener if the feed is enabled (idempotent)."""
    feed = settings.data_providers.orderbook_feed
    if not (feed.enabled and feed.ws_autostart):
        return {}
    return ensure_binance_orderbook_listener(
        store.record_diff_async,
        symbols=tuple(feed.symbols),
        max_queue_size=feed.max_queue_size,
        connect=connect,
        key=key,
    )
