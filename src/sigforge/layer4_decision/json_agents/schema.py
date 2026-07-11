from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentLlmConfig(BaseModel):
    provider: str
    model: str
    max_tool_rounds: int = 3
    fallback: Literal["rule", "skip"] = "rule"


class AgentDefinition(BaseModel):
    id: str
    name: str
    engine: Literal["rule", "llm"]
    enabled: bool = True
    tools: list[str] = Field(default_factory=list)
    required_data_kinds: list[str] = Field(default_factory=list)
    scoring_weights: dict[str, float] = Field(default_factory=dict)
    output_schema: str = "AnalystReport"
    instructions: str = ""
    llm: AgentLlmConfig | None = None
