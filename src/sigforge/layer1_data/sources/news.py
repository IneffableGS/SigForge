from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sigforge.layer1_data.models import DataKind, DataQuery


def regulatory_metadata_for_source(url: str) -> dict[str, str]:
    """Tag regulatory RSS feeds for L3/L4 weighting."""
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
        # in worker threads so the event loop (and every other L1 fetch in the
        # same snapshot) keeps running. Results keep the feed-list order.
        feeds = await asyncio.gather(
            *(asyncio.to_thread(news_feed_check.fetch_parsed_feed, url) for url in self._feed_urls),
            return_exceptions=True,
        )
        for url, feed in zip(self._feed_urls, feeds):
            if isinstance(feed, BaseException):
                continue
            for entry in feed.entries[: query.limit]:
                published = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                meta = regulatory_metadata_for_source(url)
                items.append(
                    {
                        "title": getattr(entry, "title", ""),
                        "url": getattr(entry, "link", ""),
                        "published_at": published.isoformat() if published else None,
                        "source": url,
                        **meta,
                    }
                )
        return items[: query.limit]
