from __future__ import annotations

import logging
from typing import Any

from sigforge.core.observability.analysis_trace.context import get_recorder
from sigforge.core.observability.analysis_trace.models import SpanKind
from sigforge.core.observability.analysis_trace.recorder import NullRecorder
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult

logger = logging.getLogger(__name__)


def _validate_input(schema: dict[str, Any], args: dict[str, Any]) -> str | None:
    if schema.get("type") == "object" and not isinstance(args, dict):
        return "arguments must be an object"

    for key in schema.get("required", []):
        if key not in args:
            return f"missing required property: {key}"

    if schema.get("additionalProperties") is False:
        allowed = set(schema.get("properties", {}))
        for key in args:
            if key not in allowed:
                return f"unknown property: {key}"

    return None


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool: ToolDef) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[ToolDef]:
        return [self._tools[name] for name in sorted(self._tools)]

    async def call(
        self,
        name: str,
        args: dict[str, Any],
        ctx: ToolContext,
    ) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(ok=False, error=f"unknown tool: {name}")

        if tool.auth_level != AuthLevel.NONE:
            return ToolResult(
                ok=False,
                error=f"auth level {tool.auth_level.value} not allowed in v1",
            )

        validation_error = _validate_input(tool.input_schema, args)
        if validation_error is not None:
            return ToolResult(ok=False, error=validation_error)

        rec = get_recorder()
        capture = (
            not isinstance(rec, NullRecorder)
            and getattr(rec, "_capture_tool", True)
        )
        span_id = ""
        if capture:
            try:
                span_id = rec.start_span(SpanKind.TOOL, name)
            except Exception:
                logger.exception("analysis trace tool start_span failed")
                span_id = ""

        try:
            result = await tool.handler(args, ctx)
        except Exception as exc:  # noqa: BLE001
            result = ToolResult(ok=False, error=str(exc))

        if capture and span_id:
            try:
                payload: dict[str, Any] = {"args": args, "ok": result.ok}
                if result.ok:
                    payload["data"] = result.data
                else:
                    payload["error"] = result.error
                rec.put_json_artifact(span_id, payload)
                rec.end_span(span_id, status="ok" if result.ok else "error")
            except Exception:
                logger.exception("analysis trace tool record failed")

        return result
