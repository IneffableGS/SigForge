from __future__ import annotations

from typing import Any

from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult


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

        try:
            return await tool.handler(args, ctx)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, error=str(exc))
