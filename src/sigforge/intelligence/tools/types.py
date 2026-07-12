from __future__ import annotations

from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuthLevel(StrEnum):
    NONE = "none"
    AUTHENTICATED = "authenticated"
    EXPLICIT_CONFIRM = "explicit_confirm"


class ToolResult(BaseModel):
    ok: bool
    data: Any = None
    error: str | None = None


class ToolContext(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    hub: Any | None = None
    snapshot: Any | None = None
    forecast: Any | None = None
    research: Any | None = None
    scenario: Any | None = None
    gate: Any | None = None
    symbol: str = ""
    trace_id: str = ""


ToolHandler = Callable[[dict[str, Any], ToolContext], Awaitable[ToolResult]]


class ToolDef(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    description: str
    auth_level: AuthLevel
    input_schema: dict[str, Any]
    handler: ToolHandler = Field(exclude=True)
