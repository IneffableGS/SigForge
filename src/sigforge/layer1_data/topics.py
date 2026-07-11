from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery

_KINDS_WITH_TIMEFRAME = {DataKind.OHLCV}
_KINDS_WITH_LIMIT = {
    DataKind.OHLCV,
    DataKind.NEWS,
    DataKind.ORDERBOOK,
    DataKind.TICK,
}


def make_topic(query: DataQuery) -> str:
    parts = ["crypto", query.kind.value, query.symbol]
    if query.kind in _KINDS_WITH_TIMEFRAME:
        parts.append(query.timeframe or "")
    if query.kind in _KINDS_WITH_LIMIT:
        parts.append(str(query.limit))
    return ":".join(parts)


def parse_topic(topic: str) -> dict:
    chunks = topic.split(":")
    if len(chunks) < 3 or chunks[0] != "crypto":
        raise ValueError(f"invalid topic: {topic!r}")
    kind = DataKind(chunks[1])
    symbol = chunks[2]
    timeframe: str | None = None
    limit: int | None = None
    rest = chunks[3:]
    if kind in _KINDS_WITH_TIMEFRAME:
        if not rest:
            raise ValueError(f"topic missing timeframe: {topic!r}")
        timeframe = rest[0]
        rest = rest[1:]
    if kind in _KINDS_WITH_LIMIT:
        if not rest:
            raise ValueError(f"topic missing limit: {topic!r}")
        limit = int(rest[0])
        rest = rest[1:]
    if rest:
        raise ValueError(f"topic has trailing segments: {topic!r}")
    return {"kind": kind, "symbol": symbol, "timeframe": timeframe, "limit": limit}


def topic_to_query(topic: str) -> DataQuery:
    p = parse_topic(topic)
    kwargs: dict = {"symbol": p["symbol"], "kind": p["kind"]}
    if p["timeframe"] is not None:
        kwargs["timeframe"] = p["timeframe"]
    if p["limit"] is not None:
        kwargs["limit"] = p["limit"]
    return DataQuery(**kwargs)
