from __future__ import annotations

from typing import Any

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.topics import topic_to_query
from sigforge.layer4_decision.indicators import compute_indicators

_SNAPSHOT_OHLCV_TAIL = 20
_MAX_LIST_ITEMS = 8
_MAX_STR_LEN = 200

_OBJECT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
}

_EMPTY_INPUT_SCHEMA = {
    **_OBJECT_SCHEMA,
    "properties": {},
}


def _truncate_value(value: Any) -> Any:
    if isinstance(value, str) and len(value) > _MAX_STR_LEN:
        return value[:_MAX_STR_LEN] + "…"
    if isinstance(value, list):
        truncated = [_truncate_value(item) for item in value[:_MAX_LIST_ITEMS]]
        if len(value) > _MAX_LIST_ITEMS:
            truncated.append(f"…(+{len(value) - _MAX_LIST_ITEMS})")
        return truncated
    if isinstance(value, dict):
        return {str(k): _truncate_value(v) for k, v in list(value.items())[:40]}
    return value


def _summary_from_obj(obj: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    if obj is None:
        return {"empty": True}

    data: dict[str, Any] = {}
    if hasattr(obj, "model_dump"):
        dumped = obj.model_dump(mode="json")
        for field in fields:
            if field in dumped:
                data[field] = _truncate_value(dumped[field])
    else:
        for field in fields:
            if hasattr(obj, field):
                data[field] = _truncate_value(getattr(obj, field))
            elif isinstance(obj, dict) and field in obj:
                data[field] = _truncate_value(obj[field])

    return data if data else {"empty": True}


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


async def _handle_get_forecast_summary(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    return ToolResult(
        ok=True,
        data=_summary_from_obj(ctx.forecast, ("trend", "confidence", "horizon")),
    )


async def _handle_get_scenario_summary(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    return ToolResult(
        ok=True,
        data=_summary_from_obj(
            ctx.scenario,
            (
                "scenario_bull_prob",
                "scenario_bear_prob",
                "agent_consensus",
                "key_triggers",
                "engine",
            ),
        ),
    )


async def _handle_get_alpha_gate_summary(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    return ToolResult(
        ok=True,
        data=_summary_from_obj(ctx.gate, ("allowed", "reason", "expected_edge_bps")),
    )


def _snapshot_timeframe(ctx: ToolContext) -> str:
    snap = ctx.snapshot
    if snap is None:
        return "1h"
    return getattr(snap, "timeframe", None) or "1h"


def _resolve_symbol(ctx: ToolContext) -> str:
    if ctx.symbol:
        return ctx.symbol
    snap = ctx.snapshot
    if snap is not None:
        return getattr(snap, "symbol", "") or ""
    return ""


async def _hub_snapshot(ctx: ToolContext) -> Any | None:
    if ctx.hub is None:
        return None
    symbol = _resolve_symbol(ctx)
    if not symbol:
        return None
    query = SnapshotQuery(symbol=symbol, timeframe=_snapshot_timeframe(ctx))
    return await ctx.hub.get_snapshot(query)


def _merge_non_null(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Prefer non-null values from base; fill gaps from overlay."""
    merged = dict(base)
    for key, value in overlay.items():
        if merged.get(key) is None and value is not None:
            merged[key] = value
    return merged


async def _handle_datahub_get_funding(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    snap = ctx.snapshot
    data: dict[str, Any] = {
        "funding_rate": getattr(snap, "funding_rate", None) if snap is not None else None,
        "open_interest": getattr(snap, "open_interest", None) if snap is not None else None,
    }

    # Any missing target field → try hub and merge non-null values.
    if data["funding_rate"] is None or data["open_interest"] is None:
        hub_snap = await _hub_snapshot(ctx)
        if hub_snap is not None:
            data = _merge_non_null(
                data,
                {
                    "funding_rate": getattr(hub_snap, "funding_rate", None),
                    "open_interest": getattr(hub_snap, "open_interest", None),
                },
            )
            if data["funding_rate"] is not None or data["open_interest"] is not None:
                return ToolResult(ok=True, data=data)
            return ToolResult(ok=False, error="funding_rate/open_interest missing from hub snapshot")

        # Hub unavailable / unreachable
        if data["funding_rate"] is not None or data["open_interest"] is not None:
            return ToolResult(ok=True, data=data)
        if snap is not None:
            return ToolResult(
                ok=False,
                error="funding_rate/open_interest missing from snapshot and hub unavailable",
            )
        return ToolResult(ok=False, error="funding data unavailable: no snapshot or hub")

    return ToolResult(ok=True, data=data)


async def _handle_datahub_get_onchain(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    snap = ctx.snapshot
    if snap is not None:
        onchain = getattr(snap, "onchain", None)
        if onchain:
            return ToolResult(ok=True, data=_truncate_value(dict(onchain)))

    hub_snap = await _hub_snapshot(ctx)
    if hub_snap is not None:
        onchain = getattr(hub_snap, "onchain", None)
        if onchain:
            return ToolResult(ok=True, data=_truncate_value(dict(onchain)))
        return ToolResult(ok=False, error="onchain fields missing from hub snapshot")

    if snap is not None:
        return ToolResult(ok=False, error="onchain missing from snapshot and hub unavailable")
    return ToolResult(ok=False, error="onchain data unavailable: no snapshot or hub")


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
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_get_research_summary,
        )
    )

    reg.register(
        ToolDef(
            name="get_forecast_summary",
            description="Return compact L2 forecast summary (trend/confidence/horizon).",
            auth_level=AuthLevel.NONE,
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_get_forecast_summary,
        )
    )

    reg.register(
        ToolDef(
            name="get_scenario_summary",
            description="Return compact L3.5 scenario summary from runtime context.",
            auth_level=AuthLevel.NONE,
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_get_scenario_summary,
        )
    )

    reg.register(
        ToolDef(
            name="get_alpha_gate_summary",
            description="Return alpha gate summary (allowed/reason/expected_edge_bps).",
            auth_level=AuthLevel.NONE,
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_get_alpha_gate_summary,
        )
    )

    reg.register(
        ToolDef(
            name="datahub_get_funding",
            description="Read funding_rate/open_interest from snapshot or DataHub.",
            auth_level=AuthLevel.NONE,
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_datahub_get_funding,
        )
    )

    reg.register(
        ToolDef(
            name="datahub_get_onchain",
            description="Read onchain fields from snapshot or DataHub.",
            auth_level=AuthLevel.NONE,
            input_schema=_EMPTY_INPUT_SCHEMA,
            handler=_handle_datahub_get_onchain,
        )
    )

    return reg
