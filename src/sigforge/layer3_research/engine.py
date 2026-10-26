from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer3_research.plugins.base import CognitionPlugin
from sigforge.layer3_research.schema import PartialResearch, Research
from sigforge.layer6_memory.rag import format_rag_context, retrieve_context
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer6_memory.store import MemoryStore

logger = logging.getLogger(__name__)


class ResearchEngine:
    def __init__(
        self,
        bus: EventBus | None = None,
        memory: MemoryStore | None = None,
    ) -> None:
        self._plugins: dict[str, CognitionPlugin] = {}
        self._bus = bus
        self._memory = memory

    def register(self, plugin: CognitionPlugin) -> None:
        self._plugins[plugin.plugin_id] = plugin

    async def research(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        *,
        plugins: list[str] | None = None,
        trace_id: str | None = None,
        publish: bool = True,
        use_rag: bool = True,
    ) -> Research:
        selected = plugins or list(self._plugins.keys())
        rag_context = ""
        if use_rag and self._memory is not None:
            try:
                docs = await retrieve_context(
                    self._memory,
                    symbol=symbol,
                    query=f"{symbol} market research",
                    k=3,
                )
                rag_context = format_rag_context(docs)
            except Exception as exc:  # noqa: BLE001 — RAG must not block research layer research
                logger.warning("L3 RAG retrieve failed for %s: %s", symbol, exc)

        partials: list[PartialResearch] = []
        for plugin_id in selected:
            plugin = self._plugins.get(plugin_id)
            if plugin is None:
                continue
            partials.append(
                await plugin.analyze(symbol, snapshot, snapshot.news, rag_context=rag_context)
            )

        if not partials:
            raise ValueError("No cognition plugins registered")

        merged = self._merge(symbol, partials, snapshot=snapshot)
        trace = trace_id or new_trace_id()

        if self._memory is not None:
            try:
                await self._memory.write(
                    MemoryKind.RESEARCH,
                    MemoryDoc(
                        kind=MemoryKind.RESEARCH,
                        symbol=symbol,
                        text=merged.market_summary,
                        metadata={"sentiment_score": merged.sentiment_score},
                    ),
                )
            except Exception as exc:  # noqa: BLE001 — memory write must not block research output
                logger.warning("L3 memory write failed for %s: %s", symbol, exc)

        if publish and self._bus is not None:
            await self._bus.publish(
                Event(
                    event_type=EventType.RESEARCH,
                    trace_id=trace,
                    source="layer3_research.engine",
                    payload=merged.model_dump(mode="json"),
                )
            )

        return merged

    def _merge(
        self,
        symbol: str,
        partials: list[PartialResearch],
        *,
        snapshot: MarketSnapshot | None = None,
    ) -> Research:
        news_signal: float | None = None
        headline_count = 0
        if snapshot is not None:
            headline_count = len(snapshot.news or [])
            ni = (snapshot.metadata or {}).get("news_intelligence") or {}
            if "news_signal" in ni:
                news_signal = float(ni["news_signal"])
            if "headline_count" in ni:
                headline_count = max(headline_count, int(ni["headline_count"]))

        digest_partials = [p for p in partials if p.plugin_id == "news_digest"]
        if digest_partials and news_signal is None:
            news_signal = digest_partials[0].sentiment_score

        if len(partials) == 1:
            p = partials[0]
            score = p.sentiment_score
            if news_signal is not None:
                # News is an explicit weight component (40% news / 60% plugin)
                score = max(-1.0, min(1.0, score * 0.6 + news_signal * 0.4))
            return Research(
                symbol=symbol,
                sentiment_score=score,
                confidence=p.confidence,
                key_events=p.key_events,
                event_impact=p.event_impact,
                market_summary=p.market_summary,
                news_signal=news_signal,
                news_headline_count=headline_count,
            )

        weights = [max(p.confidence, 0.01) for p in partials]
        total = sum(weights)
        sentiment = sum(p.sentiment_score * w for p, w in zip(partials, weights)) / total
        confidence = sum(p.confidence * w for p, w in zip(partials, weights)) / total
        if news_signal is not None:
            sentiment = max(-1.0, min(1.0, sentiment * 0.6 + news_signal * 0.4))
            confidence = min(0.95, confidence + 0.05 * min(headline_count, 5))
        events = []
        impacts: dict[str, float] = {}
        for p in partials:
            events.extend(p.key_events)
            impacts.update(p.event_impact)
        summaries = " | ".join(p.market_summary for p in partials if p.market_summary)
        return Research(
            symbol=symbol,
            sentiment_score=sentiment,
            confidence=confidence,
            key_events=events[:10],
            event_impact=impacts,
            market_summary=summaries,
            news_signal=news_signal,
            news_headline_count=headline_count,
        )
