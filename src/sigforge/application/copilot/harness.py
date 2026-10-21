"""Pure copilot harness primitives (P3): action contract, circuit breaker, masking.

No I/O and no clock reads. The model must answer with one JSON object, either
``{"action": "tool", "tool": ..., "args": {...}}`` or
``{"action": "final", "answer": ...}``; anything else is a ``ContractFail``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sigforge.application.copilot.tools import DEFAULT_DRAFT_BUDGET, CopilotTool

CIRCUIT_BREAKER_THRESHOLD = 5
_SENSITIVE_KEY_PARTS = ("key", "secret", "token", "password")


@dataclass(frozen=True)
class ToolCall:
    tool: str
    args: dict


@dataclass(frozen=True)
class FinalAnswer:
    answer: str


@dataclass(frozen=True)
class ContractFail:
    reason: str


def _balanced_end(raw: str, start: int) -> int | None:
    """Index just past the balanced ``{...}`` starting at ``start`` (strings respected)."""
    depth = 0
    in_str = False
    escaped = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    return None


def _first_object(raw: str) -> dict | None:
    pos = raw.find("{")
    while pos != -1:
        end = _balanced_end(raw, pos)
        if end is not None:
            try:
                value = json.loads(raw[pos:end])
            except (ValueError, RecursionError):
                value = None
            if isinstance(value, dict):
                return value
        pos = raw.find("{", pos + 1)
    return None


def parse_action(raw: str) -> ToolCall | FinalAnswer | ContractFail:
    obj = _first_object(raw if isinstance(raw, str) else "")
    if obj is None:
        return ContractFail("no json object")
    action = obj.get("action")
    if action == "tool":
        tool = obj.get("tool")
        if not isinstance(tool, str) or not tool:
            return ContractFail("missing tool")
        args = obj.get("args", {})
        if not isinstance(args, dict):
            return ContractFail("args must be an object")
        return ToolCall(tool, args)
    if action == "final":
        answer = obj.get("answer")
        if not isinstance(answer, str):
            return ContractFail("missing answer")
        return FinalAnswer(answer)
    return ContractFail("unknown action")


class FailureTracker:
    """Per-tool circuit breaker: only consecutive ``infra_error`` results count."""

    def __init__(self, threshold: int = CIRCUIT_BREAKER_THRESHOLD) -> None:
        self._threshold = threshold
        self._streak: dict[str, int] = {}

    def record(self, tool: str, status: str) -> None:
        if status == "infra_error":
            self._streak[tool] = self._streak.get(tool, 0) + 1
        else:
            self._streak[tool] = 0

    def tripped(self, tool: str) -> bool:
        return self._streak.get(tool, 0) >= self._threshold


def mask_args(args: dict) -> dict:
    return {
        k: ("***" if any(p in str(k).lower() for p in _SENSITIVE_KEY_PARTS) else v)
        for k, v in args.items()
    }


def describe_confirmation(tool: CopilotTool, args: dict) -> str:
    masked = mask_args(args)
    text = f"请确认执行工具 {tool.name}（风险等级：{tool.risk.value}），参数：{json.dumps(masked, ensure_ascii=False)}。"
    if tool.name == "draft_hypotheses":
        budget = args.get("budget", DEFAULT_DRAFT_BUDGET)
        text += f"将生成最多 {budget} 条假设草稿（PENDING），不会写入 Lifecycle Ledger，审批仍需 sf alpha approve。"
    return text
