from __future__ import annotations

import asyncio
import inspect
import logging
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

_TRACE_OHLCV_BARS = 64

logger = logging.getLogger(__name__)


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
        self._fetch_observer = None

    def set_fetch_observer(self, observer) -> None:
        """``observer(source_id, ok, latency_ms, error)`` after every non-cache fetch.

        Used for passive source health; an observer failure never affects a fetch.
        """
        self._fetch_observer = observer

    def _observe(self, source_id: str, ok: bool, latency_ms: float | None, error: str | None) -> None:
        if self._fetch_observer is None:
            return
        try:
            self._fetch_observer(source_id, ok, latency_ms, error)
        except Exception:  # noqa: BLE001
            logger.debug("fetch observer failed for source=%s", source_id, exc_info=True)

    def register(self, source: DataSource) -> None:
        self._sources[source.data_kind] = source
        self._producers[source.data_kind] = SourceProducer(source)

    def subscribe(self, topic: str, callback) -> None:
        callbacks = self._subscribers.setdefault(topic, [])
        callbacks.append(callback)
        cached = self._cache.get_by_topic(topic)
        if cached is None:
            return
        meta = dict({"cache_hit": True, "source": "cache"})
        meta.setdefault("topic", topic)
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
            logger.exception("subscriber callback failed for topic=%s", topic)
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
        if not coalesced:
            self._observe_fetch(source, source_name, payload, latency_ms)
        return payload, meta

    def _observe_fetch(self, source: DataSource, source_name: str, payload: object, latency_ms: float) -> None:
        if self._fetch_observer is None:
            return
        if isinstance(source, FallbackDataSource):
            for err in source.last_errors:
                self._observe(str(err.get("source") or source.source_id), False, None,
                              str(err.get("error") or "fallback_error")[:200])
        status = payload.get("status") if isinstance(payload, dict) else None
        if status in ("fetch_failed", "degraded", "unavailable"):
            reason = payload.get("reason") or payload.get("errors") or status
            self._observe(source_name, False, latency_ms, f"{status}: {reason}"[:200])
        else:
            self._observe(source_name, True, latency_ms, None)

    async def publish(self, topic: str, payload: object, meta: dict | None = None) -> None:
        meta = dict(meta or {})
        meta.setdefault("topic", topic)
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
                logger.exception("subscriber callback failed for topic=%s", topic)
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
        from sigforge.core.observability.analysis_trace.context import get_recorder
        from sigforge.core.observability.analysis_trace.models import SpanKind

        rec = get_recorder()
        span_id = rec.start_span(SpanKind.LAYER, "l1")
        try:
            snapshot = await self._build_snapshot(
                query,
                trace_id=trace_id,
                publish=publish,
                require_min_bars=require_min_bars,
            )
            if span_id:
                bars_kept = _record_l1_snapshot_trace(rec, span_id, snapshot)
                rec.end_span(span_id, status="ok", attrs={"bars_kept": bars_kept})
            return snapshot
        except Exception:
            if span_id:
                try:
                    rec.end_span(span_id, status="error")
                except Exception:
                    pass
            raise

    async def _build_snapshot(
        self,
        query: SnapshotQuery,
        *,
        trace_id: str | None = None,
        publish: bool = True,
        require_min_bars: int | None = None,
    ) -> MarketSnapshot:
        trace = trace_id or new_trace_id()
        sources_meta: dict[str, dict] = {}

        fetch_plan: list[tuple[str, DataQuery]] = [
            (
                "ohlcv",
                DataQuery(
                    symbol=query.symbol,
                    kind=DataKind.OHLCV,
                    timeframe=query.timeframe,
                    limit=query.ohlcv_limit,
                ),
            )
        ]
        if DataKind.FUNDING in self._sources:
            fetch_plan.append(("funding", DataQuery(symbol=query.symbol, kind=DataKind.FUNDING)))
        if DataKind.OPEN_INTEREST in self._sources:
            fetch_plan.append(
                ("open_interest", DataQuery(symbol=query.symbol, kind=DataKind.OPEN_INTEREST))
            )
        if DataKind.SOCIAL in self._sources:
            fetch_plan.append(("social", DataQuery(symbol=query.symbol, kind=DataKind.SOCIAL)))
        if query.news_limit > 0 and DataKind.NEWS in self._sources:
            fetch_plan.append(
                ("news", DataQuery(symbol=query.symbol, kind=DataKind.NEWS, limit=query.news_limit))
            )
        if DataKind.ONCHAIN in self._sources:
            fetch_plan.append(("onchain", DataQuery(symbol=query.symbol, kind=DataKind.ONCHAIN)))
        if DataKind.DERIVATIVES in self._sources:
            fetch_plan.append(
                ("derivatives", DataQuery(symbol=query.symbol, kind=DataKind.DERIVATIVES))
            )
        if DataKind.DEFI in self._sources:
            fetch_plan.append(("defi", DataQuery(symbol=query.symbol, kind=DataKind.DEFI)))
        if DataKind.MACRO in self._sources:
            fetch_plan.append(("macro", DataQuery(symbol=query.symbol, kind=DataKind.MACRO)))
        if DataKind.ORDERBOOK in self._sources:
            fetch_plan.append(
                (
                    "orderbook",
                    DataQuery(
                        symbol=query.symbol,
                        kind=DataKind.ORDERBOOK,
                        limit=query.orderbook_depth,
                    ),
                )
            )
        if DataKind.TICK in self._sources:
            fetch_plan.append(
                (
                    "orderflow",
                    DataQuery(
                        symbol=query.symbol,
                        kind=DataKind.TICK,
                        limit=query.agg_trade_limit,
                    ),
                )
            )

        fetch_results = await asyncio.gather(
            *(self._fetch_or_empty(kind_query) for _, kind_query in fetch_plan)
        )
        fetched_by_key: dict[str, tuple[object, dict]] = {}
        for (key, _), result in zip(fetch_plan, fetch_results):
            fetched_by_key[key] = result

        ohlcv_raw, ohlcv_meta = fetched_by_key["ohlcv"]
        sources_meta["ohlcv"] = ohlcv_meta
        ohlcv = [OHLCVBar(**bar) for bar in ohlcv_raw] if ohlcv_raw else []

        funding_rate = None
        mark_price = None
        index_price = None
        funding_payload = fetched_by_key.get("funding")
        if funding_payload is not None:
            funding_raw, funding_meta = funding_payload
            sources_meta["funding"] = funding_meta
            if isinstance(funding_raw, dict):
                funding_rate = funding_raw.get("funding_rate")
                mark_price = funding_raw.get("mark_price")
                index_price = funding_raw.get("index_price")

        open_interest = None
        oi_payload = fetched_by_key.get("open_interest")
        if oi_payload is not None:
            oi_raw, oi_meta = oi_payload
            sources_meta["open_interest"] = oi_meta
            if isinstance(oi_raw, dict):
                open_interest = oi_raw.get("open_interest")

        fear_greed_index = None
        social_payload = fetched_by_key.get("social")
        if social_payload is not None:
            social_raw, social_meta = social_payload
            sources_meta["social"] = social_meta
            if isinstance(social_raw, dict):
                fear_greed_index = social_raw.get("fear_greed_index")

        news: list[NewsItem] = []
        news_payload = fetched_by_key.get("news")
        if news_payload is not None:
            news_raw, news_meta = news_payload
            sources_meta["news"] = news_meta
            if isinstance(news_raw, list):
                news = [NewsItem(**item) for item in news_raw]

        onchain = None
        onchain_payload = fetched_by_key.get("onchain")
        if onchain_payload is not None:
            onchain_raw, onchain_meta = onchain_payload
            sources_meta["onchain"] = onchain_meta
            if isinstance(onchain_raw, dict):
                onchain = onchain_raw

        derivatives = None
        derivatives_payload = fetched_by_key.get("derivatives")
        if derivatives_payload is not None:
            deriv_raw, deriv_meta = derivatives_payload
            sources_meta["derivatives"] = deriv_meta
            if isinstance(deriv_raw, dict) and deriv_raw.get("status") != "fetch_failed":
                derivatives = deriv_raw

        defi = None
        defi_payload = fetched_by_key.get("defi")
        if defi_payload is not None:
            defi_raw, defi_meta = defi_payload
            sources_meta["defi"] = defi_meta
            if isinstance(defi_raw, dict) and defi_raw.get("status") != "fetch_failed":
                defi = defi_raw

        macro = None
        macro_payload = fetched_by_key.get("macro")
        if macro_payload is not None:
            macro_raw, macro_meta = macro_payload
            sources_meta["macro"] = macro_meta
            if isinstance(macro_raw, dict):
                macro = macro_raw

        orderbook = None
        orderbook_payload = fetched_by_key.get("orderbook")
        if orderbook_payload is not None:
            ob_raw, ob_meta = orderbook_payload
            sources_meta["orderbook"] = ob_meta
            if isinstance(ob_raw, dict) and ob_raw.get("bids"):
                orderbook = ob_raw

        orderflow = None
        orderflow_payload = fetched_by_key.get("orderflow")
        if orderflow_payload is not None:
            flow_raw, flow_meta = orderflow_payload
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
        digest = getattr(self._fetch_observer, "digest", None)
        if digest is not None:
            try:
                snapshot.metadata["source_health"] = digest()
            except Exception:  # noqa: BLE001 - observation only
                logger.debug("source health digest failed", exc_info=True)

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
            source = self._sources.get(query.kind)
            if isinstance(source, FallbackDataSource):
                for err in source.last_errors:
                    self._observe(str(err.get("source") or source.source_id), False, None,
                                  str(err.get("error") or "fallback_error")[:200])
            else:
                self._observe(getattr(source, "source_id", query.kind.value), False, None,
                              f"{type(exc).__name__}: {exc}"[:200])
            return None, {"error": str(exc), "source": query.kind.value}


def _record_l1_snapshot_trace(rec, span_id: str, snapshot: MarketSnapshot) -> int:
    """Emit degrade children + lean snapshot artifact. Returns bars_kept."""
    from sigforge.core.observability.analysis_trace.models import SpanKind

    sources = (snapshot.metadata or {}).get("sources") or {}
    for key, meta in sources.items():
        if not isinstance(meta, dict):
            continue
        if not (meta.get("degraded") or meta.get("fallback_errors")):
            continue
        deg_id = rec.start_span(
            SpanKind.DEGRADE,
            f"degrade:{key}",
            parent_span_id=span_id,
            attrs={
                "source_key": key,
                "source": meta.get("source"),
                "primary_source": meta.get("primary_source"),
            },
        )
        if deg_id:
            rec.end_span(
                deg_id,
                status="ok",
                attrs={
                    "degraded": bool(meta.get("degraded")),
                    "fallback_errors": meta.get("fallback_errors") or [],
                },
            )

    ohlcv = list(snapshot.ohlcv or [])
    bars_kept = min(len(ohlcv), _TRACE_OHLCV_BARS)
    meta = dict(snapshot.metadata or {})
    sources = meta.get("sources") or {}
    payload = {
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "metadata": meta,
        "sources": sources,
        "ohlcv": [bar.model_dump(mode="json") for bar in ohlcv[-bars_kept:]],
    }
    rec.put_json_artifact(span_id, payload)
    return bars_kept
