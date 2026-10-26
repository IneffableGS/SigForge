from __future__ import annotations

import asyncio
import math
import re
from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.models import DataKind, DataQuery


def regulatory_metadata_for_source(url: str) -> dict[str, str]:
    """Tag regulatory RSS feeds for research layer/decision layer weighting."""
    lower = (url or "").lower()
    if "sec.gov" in lower:
        return {"regulatory_tag": "sec", "impact_hint": "high"}
    if "cftc.gov" in lower:
        return {"regulatory_tag": "cftc", "impact_hint": "high"}
    if "federalreserve.gov" in lower:
        return {"regulatory_tag": "fed", "impact_hint": "high"}
    if "cnbc.com" in lower:
        return {"regulatory_tag": "macro_media", "impact_hint": "medium"}
    return {"regulatory_tag": "other", "impact_hint": "low"}


# Headline names of the universe v2 assets (the ticker itself is matched as an
# upper-case word, e.g. "SOL", so "solution" never matches).
_ASSET_NAMES = {
    "BTC": ("bitcoin",), "ETH": ("ethereum", "ether"), "SOL": ("solana",), "BNB": ("bnb",),
    "XRP": ("xrp", "ripple"), "ADA": ("cardano",), "APT": ("aptos",), "ARB": ("arbitrum",),
    "ATOM": ("cosmos",), "AVAX": ("avalanche",), "BCH": ("bitcoin cash",), "DOGE": ("dogecoin",),
    "DOT": ("polkadot",), "LINK": ("chainlink",), "LTC": ("litecoin",), "NEAR": ("near protocol",),
    "OP": ("optimism",), "POL": ("polygon",), "SUI": ("sui",), "UNI": ("uniswap",),
}
REGULATORY_PRIORITY_WINDOW = timedelta(hours=48)


def mentions_asset(title: str, symbol: str) -> bool:
    base = symbol.split(":")[0].split("/")[0].upper()
    if re.search(rf"\b{re.escape(base)}\b", title or ""):
        return True
    lower = (title or "").lower()
    return any(re.search(rf"\b{re.escape(name)}\b", lower) for name in _ASSET_NAMES.get(base, ()))


def select_news(per_feed: list[list[dict]], *, symbol: str, limit: int, now: datetime | None = None) -> list[dict]:
    """Pick ``limit`` headlines across feeds instead of the first feed's ``limit``.

    2026-10-26 (HG-FIX-1026E, D2): concatenating feeds in config order and
    cutting at ``limit`` (10) let the first feed fill every slot, so 12 of 13
    feeds (including the Fed / SEC / CFTC ones) never reached a snapshot.
    Each feed now contributes at most ceil(limit / active feeds) of its newest
    items; then recent (48 h) regulatory items, items naming the asset, and the
    rest are ordered by tier and recency.
    """
    if limit <= 0:
        return []
    now = now or datetime.now(timezone.utc)
    active = [items for items in per_feed if items]
    if not active:
        return []
    cap = max(1, math.ceil(limit / len(active)))

    def published(item: dict) -> datetime | None:
        try:
            return datetime.fromisoformat(item["published_at"]) if item.get("published_at") else None
        except ValueError:
            return None

    pool = []
    for items in active:
        newest = sorted(items, key=lambda i: published(i) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        pool.extend(newest[:cap])

    def rank(item: dict):
        ts = published(item)
        regulatory = item.get("impact_hint") == "high" and ts is not None and now - ts <= REGULATORY_PRIORITY_WINDOW
        tier = 0 if regulatory else (1 if mentions_asset(item.get("title", ""), symbol) else 2)
        return (tier, -(ts.timestamp() if ts else float("-inf")))

    return sorted(pool, key=rank)[:limit]


class StaticNewsSource:
    """Lightweight news source for tests; production can swap RSS/CryptoPanic adapter."""

    source_id = "static_news"
    data_kind = DataKind.NEWS

    def __init__(self, items: list[dict] | None = None) -> None:
        self._items = items or []

    async def fetch(self, query: DataQuery) -> list[dict]:
        del query
        return self._items


class ArchivingNewsSource:
    """Wrap a news source and persist fetched headlines."""

    def __init__(self, inner, archive) -> None:
        self._inner = inner
        self._archive = archive
        self.source_id = getattr(inner, "source_id", "archiving_news")
        self.data_kind = getattr(inner, "data_kind", None)

    async def fetch(self, query):
        items = await self._inner.fetch(query)
        if items:
            self._archive.store(query.symbol, items)
        return items


class RssNewsSource:
    """Minimal RSS fetcher — returns empty list on failure (graceful degradation)."""

    source_id = "rss_news"
    data_kind = DataKind.NEWS

    def __init__(self, feed_urls: list[str] | None = None) -> None:
        self._feed_urls = feed_urls or []

    async def fetch(self, query: DataQuery) -> list[dict]:
        if not self._feed_urls:
            return []
        items: list[dict] = []
        try:
            from sigforge.layer1_data import news_feed_check
        except ImportError:
            return items

        # fetch_parsed_feed is a blocking HTTP call: run the feeds concurrently
        # in worker threads so the event loop (and every other data layer fetch in the
        # same snapshot) keeps running.
        feeds = await asyncio.gather(
            *(asyncio.to_thread(news_feed_check.fetch_parsed_feed, url) for url in self._feed_urls),
            return_exceptions=True,
        )
        per_feed: list[list[dict]] = []
        for url, feed in zip(self._feed_urls, feeds):
            if isinstance(feed, BaseException):
                continue
            feed_items: list[dict] = []
            per_feed.append(feed_items)
            for entry in feed.entries[: query.limit]:
                published = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                meta = regulatory_metadata_for_source(url)
                feed_items.append(
                    {
                        "title": getattr(entry, "title", ""),
                        "url": getattr(entry, "link", ""),
                        "published_at": published.isoformat() if published else None,
                        "source": url,
                        **meta,
                    }
                )
        return select_news(per_feed, symbol=query.symbol, limit=query.limit)
