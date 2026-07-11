from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sigforge.workflow.context import WorkflowContext

NodeHandler = Callable[[WorkflowContext, dict[str, Any]], Awaitable[dict[str, Any]]]


class NodeRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, NodeHandler] = {}

    def register(self, type_name: str, handler: NodeHandler) -> None:
        if type_name in self._handlers:
            raise ValueError(f"node type already registered: {type_name}")
        self._handlers[type_name] = handler

    def get(self, type_name: str) -> NodeHandler:
        try:
            return self._handlers[type_name]
        except KeyError as exc:
            raise KeyError(f"unknown node type: {type_name}") from exc

    def known_types(self) -> set[str]:
        return set(self._handlers)
