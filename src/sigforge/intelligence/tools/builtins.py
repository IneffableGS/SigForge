from __future__ import annotations

from typing import Any

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.topics import topic_to_query
from sigforge.layer4_decision.indicators import compute_indicators

_SNAPSHOT_OHLCV_TAIL = 20

_OBJECT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
}


async def _handle_compute_indicators(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    indicators = compute_indicators(args["ohlcv"])
    return ToolResult(ok=True, data=indicators)


async def _handle_datahub_get_snapshot(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    if ctx.hub is None:
        return ToolResult(ok=False, error="hub not available in context")

    query = SnapshotQuery(
        symbol=args["symbol"],
        timeframe=args.get("timeframe", "1h"),
    )
    snapshot = await ctx.hub.get_snapshot(query)
    data = snapshot.model_dump(mode="json")
    ohlcv = data.get("ohlcv")
    if isinstance(ohlcv, list) and len(ohlcv) > _SNAPSHOT_OHLCV_TAIL:
        data["ohlcv"] = ohlcv[-_SNAPSHOT_OHLCV_TAIL:]
    return ToolResult(ok=True, data=data)


async def _handle_datahub_get_topic(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    if ctx.hub is None:
        return ToolResult(ok=False, error="hub not available in context")

    topic = args["topic"]
    if args.get("refresh"):
        payload = await ctx.hub.refresh(topic)
        meta = {"refreshed": True, "topic": topic}
    else:
        query = topic_to_query(topic)
        payload, meta = await ctx.hub.fetch_kind(query)
    return ToolResult(ok=True, data={"payload": payload, "meta": meta})


async def _handle_get_research_summary(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    research = ctx.research
    if research is None:
        return ToolResult(ok=True, data={"empty": True})

    if hasattr(research, "model_dump"):
        return ToolResult(ok=True, data=research.model_dump(mode="json"))

    return ToolResult(ok=True, data=research)


def build_builtin_registry() -> ToolRegistry:
    reg = ToolRegistry()

    reg.register(
        ToolDef(
            name="compute_indicators",
            description="Compute MA/RSI/ATR and related indicators from OHLCV bars.",
            auth_level=AuthLevel.NONE,
            input_schema={
                **_OBJECT_SCHEMA,
                "properties": {
                    "ohlcv": {
                        "type": "array",
                        "items": {"type": "object"},
                    },
                },
                "required": ["ohlcv"],
            },
            handler=_handle_compute_indicators,
        )
    )

    reg.register(
        ToolDef(
            name="datahub_get_snapshot",
            description="Fetch a market snapshot via DataHub (OHLCV tail truncated).",
            auth_level=AuthLevel.NONE,
            input_schema={
                **_OBJECT_SCHEMA,
                "properties": {
                    "symbol": {"type": "string"},
                    "timeframe": {"type": "string"},
                },
                "required": ["symbol"],
            },
            handler=_handle_datahub_get_snapshot,
        )
    )

    reg.register(
        ToolDef(
            name="datahub_get_topic",
            description="Fetch or refresh a DataHub topic payload with cache metadata.",
            auth_level=AuthLevel.NONE,
            input_schema={
                **_OBJECT_SCHEMA,
                "properties": {
                    "topic": {"type": "string"},
                    "refresh": {"type": "boolean"},
                },
                "required": ["topic"],
            },
            handler=_handle_datahub_get_topic,
        )
    )

    reg.register(
        ToolDef(
            name="get_research_summary",
            description="Return injected L3 research summary from runtime context.",
            auth_level=AuthLevel.NONE,
            input_schema={
                **_OBJECT_SCHEMA,
                "properties": {},
            },
            handler=_handle_get_research_summary,
        )
    )

    return reg
