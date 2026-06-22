from __future__ import annotations

from typing import Protocol, runtime_checkable

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.schema import PartialResearch


@runtime_checkable
class CognitionPlugin(Protocol):
    plugin_id: str

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch: ...
