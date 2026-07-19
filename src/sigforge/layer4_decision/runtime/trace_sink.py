"""Lightweight session trace sink (bridges to analysis_trace later)."""

from __future__ import annotations

from typing import Any


class TraceSink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def record(self, event: str, **attrs: Any) -> None:
        payload = {"event": event, **attrs}
        self.events.append(payload)

    def ref_for(self, session_id: str) -> str:
        return f"trace://agent_runtime/{session_id}"
