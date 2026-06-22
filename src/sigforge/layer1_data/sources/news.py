from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer1_data.models import DataKind, DataQuery


class StaticNewsSource:
    """Lightweight news source for tests; production can swap RSS/CryptoPanic adapter."""

    source_id = "static_news"
    data_kind = DataKind.NEWS

    def __init__(self, items: list[dict] | None = None) -> None:
        self._items = items or []

    async def fetch(self, query: DataQuery) -> list[dict]:
        del query
        return self._items


class RssNewsSource:
    """Minimal RSS fetcher — returns empty list on failure (graceful degradation)."""

    source_id = "rss_news"
    data_kind = DataKind.NEWS

    def __init__(self, feed_urls: list[str] | None = None) -> None:
        self._feed_urls = feed_urls or []

    async def fetch(self, query: DataQuery) -> list[dict]:
        del query
        if not self._feed_urls:
            return []
        items: list[dict] = []
        try:
            import feedparser  # optional; only when feeds configured
        except ImportError:
            return items
        for url in self._feed_urls:
            try:
                feed = feedparser.parse(url)
            except Exception:
                continue
            for entry in feed.entries[: query.limit]:
                published = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                items.append(
                    {
                        "title": getattr(entry, "title", ""),
                        "url": getattr(entry, "link", ""),
                        "published_at": published.isoformat() if published else None,
                        "source": url,
                    }
                )
        return items[: query.limit]
