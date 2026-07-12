from __future__ import annotations

import json
import logging
import os
from collections.abc import Awaitable, Callable
from typing import Any

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import ToolContext
from sigforge.layer4_decision.json_agents.schema import AgentDefinition
from sigforge.layer4_decision.schema import AnalystReport

logger = logging.getLogger(__name__)

LlmClient = Callable[[dict[str, Any]], Awaitable[dict[str, Any] | str]]


def fallback_mode(definition: AgentDefinition) -> str:
    if definition.llm is None:
        return "rule"
    return definition.llm.fallback


async def run(
    definition: AgentDefinition,
    ctx: ToolContext,
    tools: ToolRegistry | None,
    *,
    llm_client: LlmClient | None = None,
) -> AnalystReport | None:
    max_tool_rounds = _max_tool_rounds(definition)

    if llm_client is None:
        # Real provider integration can be added later.
        if not _has_api_key():
            return None
        logger.info("LLM API key detected but no llm_client provided for %s", definition.id)
        return None

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": "Return AnalystReport JSON only.",
        },
        {
            "role": "user",
            "content": json.dumps(_build_input_payload(definition, ctx), ensure_ascii=False),
        },
    ]

    for round_no in range(1, max_tool_rounds + 1):
        response = await llm_client(
            {
                "round": round_no,
                "max_tool_rounds": max_tool_rounds,
                "definition": definition.model_dump(mode="json"),
                "messages": messages,
            }
        )

        normalized = _normalize_response(response)
        final_payload = normalized["final"]
        if final_payload is not None:
            report = _parse_report(final_payload, default_agent_id=definition.id)
            if report is not None:
                metadata = dict(report.metadata)
                metadata["engine"] = "llm"
                report.metadata = metadata
                return report

        tool_calls = normalized["tool_calls"]
        if not tool_calls:
            break
        if tools is None:
            break

        for call in tool_calls:
            name = call.get("name")
            args = call.get("arguments")
            if not isinstance(name, str) or not isinstance(args, dict):
                continue
            result = await tools.call(name, args, ctx)
            messages.append(
                {
                    "role": "tool",
                    "name": name,
                    "content": json.dumps(result.model_dump(mode="json"), ensure_ascii=False),
                }
            )

    return None


def _has_api_key() -> bool:
    from sigforge.intelligence.llm_client import llm_configured
    from sigforge.core.config.settings import load_sigforge_settings

    return llm_configured(load_sigforge_settings().llm)


def _max_tool_rounds(definition: AgentDefinition) -> int:
    if definition.llm is None:
        return 1
    try:
        value = int(definition.llm.max_tool_rounds)
    except (TypeError, ValueError):
        return 1
    return max(1, value)


def _build_input_payload(definition: AgentDefinition, ctx: ToolContext) -> dict[str, Any]:
    return {
        "agent_id": definition.id,
        "agent_name": definition.name,
        "instructions": definition.instructions,
        "symbol": ctx.symbol,
        "snapshot": _to_jsonable(ctx.snapshot),
        "forecast": _to_jsonable(ctx.forecast),
        "research": _to_jsonable(ctx.research),
    }


def _to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if hasattr(value, "model_dump"):
        return _to_jsonable(value.model_dump(mode="json"))
    return str(value)


def _normalize_response(response: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(response, str):
        return {"final": response, "tool_calls": []}

    final = response.get("final")
    if final is None:
        final = response.get("content")

    tool_calls = response.get("tool_calls")
    if not isinstance(tool_calls, list):
        tool_calls = []

    normalized_calls: list[dict[str, Any]] = []
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        name = call.get("name")
        arguments = call.get("arguments")

        function_obj = call.get("function")
        if isinstance(function_obj, dict):
            name = function_obj.get("name", name)
            arguments = function_obj.get("arguments", arguments)

        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}

        normalized_calls.append({"name": name, "arguments": arguments})

    return {"final": final, "tool_calls": normalized_calls}


def _parse_report(payload: Any, *, default_agent_id: str) -> AnalystReport | None:
    data: Any = payload
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return None

    if isinstance(data, dict) and isinstance(data.get("report"), dict):
        data = data["report"]

    if not isinstance(data, dict):
        return None

    if "agent_id" not in data:
        data = {**data, "agent_id": default_agent_id}

    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        data = {**data, "metadata": {}}

    try:
        return AnalystReport.model_validate(data)
    except Exception:  # noqa: BLE001
        return None
