from __future__ import annotations

import asyncio
import inspect
import time
from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer1_data.cache import MarketDataCache
from sigforge.layer1_data.coalesce import InFlightCoalescer
from sigforge.layer1_data.models import (
    DataKind,
    DataQuery,
    MarketSnapshot,
    NewsItem,
    OHLCVBar,
    SnapshotQuery,
)
from sigforge.layer1_data.producer import SourceProducer
from sigforge.layer1_data.quality import assess_data_quality
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.base import DataSource
from sigforge.layer1_data.topics import make_topic, topic_to_query

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus


class MarketDataHub:
    """Unified market data access — upper layers must not call sources directly."""

    def __init__(
        self,
        cache: MarketDataCache | None = None,
        bus: EventBus | None = None,
    ) -> None:
        self._sources: dict[DataKind, DataSource] = {}
        self._producers: dict[DataKind, SourceProducer] = {}
        self._cache = cache or MarketDataCache()
        self._bus = bus
        self._coalescer = InFlightCoalescer()
        self._subscribers: dict[str, list] = {}

    def register(self, source: DataSource) -> None:
        self._sources[source.data_kind] = source
        self._producers[source.data_kind] = SourceProducer(source)

    def subscribe(self, topic: str, callback) -> None:
        callbacks = self._subscribers.setdefault(topic, [])
        callbacks.append(callback)
        cached = self._cache.get_by_topic(topic)
        if cached is None:
            return
        meta = {"cache_hit": True, "topic": topic, "source": "cache"}
        try:
            result = callback(cached, meta)
            if inspect.isawaitable(result):
                # subscribe is sync; schedule async callback delivery if needed.
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    if inspect.iscoroutine(result):
                        result.close()
                else:
                    loop.create_task(result)
        except Exception:  # noqa: BLE001
            return

    def unsubscribe(self, topic: str, callback) -> None:
        callbacks = self._subscribers.get(topic)
        if not callbacks:
            return
        self._subscribers[topic] = [registered for registered in callbacks if registered is not callback]
        if not self._subscribers[topic]:
            self._subscribers.pop(topic, None)

    async def refresh(self, topic: str) -> object:
        self._cache.invalidate_topic(topic)
        payload, _ = await self.fetch_kind(topic_to_query(topic))
        return payload

    async def fetch_kind(self, query: DataQuery) -> tuple[object, dict]:
        """Fetch a single data kind with cache metadata."""
        started = time.perf_counter()
        topic = make_topic(query)
        ttl_sec = self._cache.ttl_for(query.kind)
        cached = self._cache.get_by_topic(topic)
        if cached is not None:
            latency_ms = (time.perf_counter() - started) * 1000
            return cached, {
                "cache_hit": True,
                "coalesced": False,
                "latency_ms": latency_ms,
                "source": "cache",
                "topic": topic,
                "ttl_sec": ttl_sec,
            }

        source = self._sources.get(query.kind)
        producer = self._producers.get(query.kind)
        if source is None or producer is None:
            raise KeyError(f"No DataSource registered for kind={query.kind}")

        async def _refresh() -> object:
            refreshed = await producer.refresh([topic])
            payload = refreshed[topic]
            self._cache.set(query, payload)
            source_name = source.source_id
            if isinstance(source, FallbackDataSource):
                source_name = source.last_source_id or source.source_id
            await self.publish(topic, payload, meta={"source": source_name})
            return payload

        payload, coalesced = await self._coalescer.do_with_meta(topic, _refresh)
        latency_ms = (time.perf_counter() - started) * 1000
        source_name = source.source_id
        if isinstance(source, FallbackDataSource):
            source_name = source.last_source_id or source.source_id
        meta = {
            "cache_hit": False,
            "coalesced": coalesced,
            "latency_ms": latency_ms,
            "source": source_name,
            "topic": topic,
            "ttl_sec": ttl_sec,
        }
        if isinstance(source, FallbackDataSource):
            meta["primary_source"] = source.primary_source_id
            if source_name != source.primary_source_id or source.last_errors:
                meta["degraded"] = True
            if source.last_errors:
                meta["fallback_errors"] = source.last_errors
        return payload, meta

    async def publish(self, topic: str, payload: object, meta: dict | None = None) -> None:
        try:
            parsed_query = topic_to_query(topic)
        except (ValueError, TypeError):
            parsed_query = None
        if parsed_query is not None:
            self._cache.set_by_topic(topic, payload, kind=parsed_query.kind)

        callbacks = list(self._subscribers.get(topic, []))
        for callback in callbacks:
            try:
                result = callback(payload, meta)
                if inspect.isawaitable(result):
                    await result
            except Exception:  # noqa: BLE001
                continue

        if self._bus is not None:
            await self._bus.publish(
                Event(
                    event_type=EventType.DATA_TOPIC,
                    trace_id=new_trace_id(),
                    source="layer1_data.hub",
                    payload={"topic": topic, "data": payload, "meta": meta},
                )
            )

    async def get_snapshot(
        self,
        query: SnapshotQuery,
        *,
        trace_id: str | None = None,
        publish: bool = True,
        require_min_bars: int | None = None,
    ) -> MarketSnapshot:
        trace = trace_id or new_trace_id()
        sources_meta: dict[str, dict] = {}

        ohlcv_query = DataQuery(
            symbol=query.symbol,
            kind=DataKind.OHLCV,
            timeframe=query.timeframe,
            limit=query.ohlcv_limit,
        )
        ohlcv_raw, ohlcv_meta = await self._fetch_or_empty(ohlcv_query)
        sources_meta["ohlcv"] = ohlcv_meta
        ohlcv = [OHLCVBar(**bar) for bar in ohlcv_raw] if ohlcv_raw else []

        funding_rate = None
        mark_price = None
        index_price = None
        if DataKind.FUNDING in self._sources:
            funding_query = DataQuery(symbol=query.symbol, kind=DataKind.FUNDING)
            funding_raw, funding_meta = await self._fetch_or_empty(funding_query)
            sources_meta["funding"] = funding_meta
            if isinstance(funding_raw, dict):
                funding_rate = funding_raw.get("funding_rate")
                mark_price = funding_raw.get("mark_price")
                index_price = funding_raw.get("index_price")

        open_interest = None
        if DataKind.OPEN_INTEREST in self._sources:
            oi_query = DataQuery(symbol=query.symbol, kind=DataKind.OPEN_INTEREST)
            oi_raw, oi_meta = await self._fetch_or_empty(oi_query)
            sources_meta["open_interest"] = oi_meta
            if isinstance(oi_raw, dict):
                open_interest = oi_raw.get("open_interest")

        fear_greed_index = None
        if DataKind.SOCIAL in self._sources:
            social_query = DataQuery(symbol=query.symbol, kind=DataKind.SOCIAL)
            social_raw, social_meta = await self._fetch_or_empty(social_query)
            sources_meta["social"] = social_meta
            if isinstance(social_raw, dict):
                fear_greed_index = social_raw.get("fear_greed_index")

        news: list[NewsItem] = []
        if query.news_limit > 0 and DataKind.NEWS in self._sources:
            news_query = DataQuery(
                symbol=query.symbol,
                kind=DataKind.NEWS,
                limit=query.news_limit,
            )
            news_raw, news_meta = await self._fetch_or_empty(news_query)
            sources_meta["news"] = news_meta
            if isinstance(news_raw, list):
                news = [NewsItem(**item) for item in news_raw]

        onchain = None
        if DataKind.ONCHAIN in self._sources:
            onchain_query = DataQuery(symbol=query.symbol, kind=DataKind.ONCHAIN)
            onchain_raw, onchain_meta = await self._fetch_or_empty(onchain_query)
            sources_meta["onchain"] = onchain_meta
            if isinstance(onchain_raw, dict):
                onchain = onchain_raw

        derivatives = None
        if DataKind.DERIVATIVES in self._sources:
            deriv_query = DataQuery(symbol=query.symbol, kind=DataKind.DERIVATIVES)
            deriv_raw, deriv_meta = await self._fetch_or_empty(deriv_query)
            sources_meta["derivatives"] = deriv_meta
            if isinstance(deriv_raw, dict) and deriv_raw.get("status") != "fetch_failed":
                derivatives = deriv_raw

        defi = None
        if DataKind.DEFI in self._sources:
            defi_query = DataQuery(symbol=query.symbol, kind=DataKind.DEFI)
            defi_raw, defi_meta = await self._fetch_or_empty(defi_query)
            sources_meta["defi"] = defi_meta
            if isinstance(defi_raw, dict) and defi_raw.get("status") != "fetch_failed":
                defi = defi_raw

        macro = None
        if DataKind.MACRO in self._sources:
            macro_query = DataQuery(symbol=query.symbol, kind=DataKind.MACRO)
            macro_raw, macro_meta = await self._fetch_or_empty(macro_query)
            sources_meta["macro"] = macro_meta
            if isinstance(macro_raw, dict):
                macro = macro_raw

        orderbook = None
        if DataKind.ORDERBOOK in self._sources:
            ob_query = DataQuery(
                symbol=query.symbol,
                kind=DataKind.ORDERBOOK,
                limit=query.orderbook_depth,
            )
            ob_raw, ob_meta = await self._fetch_or_empty(ob_query)
            sources_meta["orderbook"] = ob_meta
            if isinstance(ob_raw, dict) and ob_raw.get("bids"):
                orderbook = ob_raw

        orderflow = None
        if DataKind.TICK in self._sources:
            flow_query = DataQuery(
                symbol=query.symbol,
                kind=DataKind.TICK,
                limit=query.agg_trade_limit,
            )
            flow_raw, flow_meta = await self._fetch_or_empty(flow_query)
            sources_meta["orderflow"] = flow_meta
            if isinstance(flow_raw, dict) and flow_raw.get("trade_count", 0) > 0:
                orderflow = flow_raw

        market_type = query.market_type

        snapshot = MarketSnapshot(
            symbol=query.symbol,
            timeframe=query.timeframe,
            market_type=market_type,
            ohlcv=ohlcv,
            funding_rate=funding_rate,
            open_interest=open_interest,
            mark_price=mark_price,
            index_price=index_price,
            orderbook=orderbook,
            orderflow=orderflow,
            fear_greed_index=fear_greed_index,
            news=news,
            onchain=onchain,
            derivatives=derivatives,
            defi=defi,
            macro=macro,
            metadata={"sources": sources_meta, "trace_id": trace},
        )
        quality = assess_data_quality(snapshot)
        snapshot.metadata["data_quality"] = quality.model_dump(mode="json")

        if publish and self._bus is not None:
            await self._bus.publish(
                Event(
                    event_type=EventType.MARKET_DATA,
                    trace_id=trace,
                    source="layer1_data.hub",
                    payload=snapshot.model_dump(mode="json"),
                )
            )

        if require_min_bars is not None:
            from sigforge.layer1_data.snapshot_guard import require_tradeable_snapshot

            require_tradeable_snapshot(snapshot, min_bars=require_min_bars)

        return snapshot

    async def _fetch_or_empty(self, query: DataQuery) -> tuple[object, dict]:
        if query.kind not in self._sources:
            return None, {"skipped": True}
        try:
            return await self.fetch_kind(query)
        except Exception as exc:
            return None, {"error": str(exc), "source": query.kind.value}
