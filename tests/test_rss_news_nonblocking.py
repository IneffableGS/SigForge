"""RssNewsSource must not block the event loop while fetching feeds.

Regression: feeds were fetched sequentially with a synchronous HTTP call
inside the coroutine, which froze every concurrent data layer fetch (OHLCV, funding,
open interest) until all feeds finished; their wait_for then reported
spurious "timeout after 22s" fallback misses.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import sigforge.layer1_data.news_feed_check as feed_check
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.news import RssNewsSource

FEEDS = ["https://a.example/rss", "https://b.example/rss", "https://c.example/rss"]
DELAY = {"https://a.example/rss": 0.6, "https://b.example/rss": 0.2, "https://c.example/rss": 0.4}


def _feed(url: str, n: int = 2):
    return SimpleNamespace(
        entries=[SimpleNamespace(title=f"{url}#{i}", link=f"{url}/{i}", published_parsed=None) for i in range(n)]
    )


def _slow_fetch(url, *, timeout=15.0):
    time.sleep(DELAY[url])  # blocking, like the real httpx.get
    return _feed(url)


def _query(limit: int = 100) -> DataQuery:
    return DataQuery(symbol="BTC/USDT", kind=DataKind.NEWS, limit=limit)


def test_fetch_does_not_block_other_coroutines(monkeypatch):
    monkeypatch.setattr(feed_check, "fetch_parsed_feed", _slow_fetch)
    ticks: list[float] = []

    async def ticker():
        start = time.perf_counter()
        while time.perf_counter() - start < 0.5:
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.02)

    async def run():
        t0 = time.perf_counter()
        items, _ = await asyncio.gather(RssNewsSource(FEEDS).fetch(_query()), ticker())
        return items, time.perf_counter() - t0

    items, elapsed = asyncio.run(run())
    # The ticker kept running while the feeds were being fetched.
    assert len(ticks) >= 10
    # Feeds run concurrently: well under the 1.2s sequential sum.
    assert elapsed < 1.0
    assert len(items) == 6


def test_every_feed_is_represented(monkeypatch):
    monkeypatch.setattr(feed_check, "fetch_parsed_feed", _slow_fetch)
    items = asyncio.run(RssNewsSource(FEEDS).fetch(_query()))
    assert sorted(i["source"] for i in items) == sorted(u for u in FEEDS for _ in range(2))


def test_failing_feed_is_skipped(monkeypatch):
    def fetch(url, *, timeout=15.0):
        if url == "https://b.example/rss":
            raise RuntimeError("HTTP 403")
        return _feed(url)

    monkeypatch.setattr(feed_check, "fetch_parsed_feed", fetch)
    items = asyncio.run(RssNewsSource(FEEDS).fetch(_query()))
    assert sorted(i["source"] for i in items) == ["https://a.example/rss"] * 2 + ["https://c.example/rss"] * 2


def test_limit_is_shared_across_feeds(monkeypatch):
    # D2 (2026-10-26): the first feed used to take every slot.
    monkeypatch.setattr(feed_check, "fetch_parsed_feed", lambda url, *, timeout=15.0: _feed(url, n=5))
    items = asyncio.run(RssNewsSource(FEEDS).fetch(_query(limit=3)))
    assert len(items) == 3
    assert {i["source"] for i in items} == set(FEEDS)


def test_no_feeds_returns_empty():
    assert asyncio.run(RssNewsSource([]).fetch(_query())) == []
