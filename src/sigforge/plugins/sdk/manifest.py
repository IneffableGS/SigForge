from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PluginManifest(BaseModel):
    plugin_id: str
    version: str
    binds_engine: Literal["research", "forecast", "data", "tools", "execution", "other"]
    tier: Literal[0, 1, 2, 3]
    permissions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    contract_version: str = "1"
    engine_version_range: str = "*"
    entry: str = ""
    capabilities: list[str] = Field(default_factory=list)
