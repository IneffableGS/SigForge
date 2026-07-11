from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class NodeDef(BaseModel):
    type: str
    needs: list[str] = Field(default_factory=list)
    enabled: bool = True
    params: dict[str, Any] = Field(default_factory=dict)


class WorkflowDef(BaseModel):
    name: str
    version: int = 1
    description: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)
    nodes: dict[str, NodeDef]


class NodeResult(BaseModel):
    status: str
    latency_ms: float = 0.0
    error: str | None = None
    output: dict[str, Any] = Field(default_factory=dict)


class WorkflowResult(BaseModel):
    name: str
    status: str
    node_results: dict[str, NodeResult] = Field(default_factory=dict)
    error: str | None = None
    elapsed_ms: float = 0.0
