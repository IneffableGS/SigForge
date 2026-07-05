from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.web_scrape.obscura_client import ObscuraFetchClient, domain_allowed


class ObscuraWebNewsSource:
    """Supplementary news from configured URLs via Obscura (or HTTP fallback)."""

    source_id = "obscura_web"
    data_kind = DataKind.NEWS

    def __init__(
        self,
        *,
        urls: list[str] | None = None,
        symbol_urls: dict[str, list[str]] | None = None,
        allowed_domains: list[str] | None = None,
        obscura_cmd: str = "obscura",
        max_chars: int = 1200,
    ) -> None:
        self._urls = list(urls or [])
        self._symbol_urls = {k.upper(): list(v) for k, v in (symbol_urls or {}).items()}
        self._allowed = list(allowed_domains or [])
        self._client = ObscuraFetchClient(obscura_cmd=obscura_cmd)
        self._max_chars = max(200, max_chars)

    def _urls_for(self, symbol: str) -> list[str]:
        base = symbol.split(":")[0].split("/")[0].upper()
        extra = self._symbol_urls.get(base, [])
        merged = list(dict.fromkeys([*extra, *self._urls]))
        return [u for u in merged if domain_allowed(u, self._allowed)]

    async def fetch(self, query: DataQuery) -> list[dict]:
        targets = self._urls_for(query.symbol)
        if not targets:
            return []

        items: list[dict] = []
        now = datetime.now(timezone.utc).isoformat()
        for url in targets[: query.limit]:
            text = await self._client.fetch_text(url)
            if not text:
                continue
            snippet = text[: self._max_chars].replace("\n", " ").strip()
            items.append(
                {
                    "title": f"Web scrape: {url[:80]}",
                    "url": url,
                    "published_at": now,
                    "source": self.source_id,
                    "body": snippet,
                    "scrape_engine": "obscura" if self._client.obscura_available else "http",
                }
            )
        return items
