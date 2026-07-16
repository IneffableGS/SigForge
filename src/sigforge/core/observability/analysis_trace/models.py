from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


class SpanKind(StrEnum):
    LAYER = "layer"
    PHASE = "phase"
    AGENT = "agent"
    LLM = "llm"
    TOOL = "tool"
    CALC = "calc"
    DEGRADE = "degrade"


class TierPolicy(StrEnum):
    HOT_ONLY = "hot_only"
    PROMOTE_TO_COLD = "promote_to_cold"
    SUMMARIZE_ON_COLD = "summarize_on_cold"


class AnalysisTraceRecord(BaseModel):
    trace_id: str
    symbol: str
    profile: str = ""
    started_at: str = Field(default_factory=_utc_now_iso)
    ended_at: str | None = None
    status: str = "running"
    config_fingerprint: str = ""
    decision_summary: dict[str, Any] = Field(default_factory=dict)
    storage_tier: str = "hot"
    archive_path: str | None = None


class SpanRecord(BaseModel):
    span_id: str = Field(default_factory=_new_id)
    trace_id: str
    parent_span_id: str | None = None
    kind: SpanKind
    name: str
    status: str
    started_at: str = Field(default_factory=_utc_now_iso)
    ended_at: str | None = None
    attrs: dict[str, Any] = Field(default_factory=dict)
    artifact_refs: list[str] = Field(default_factory=list)


class ArtifactRecord(BaseModel):
    artifact_id: str = Field(default_factory=_new_id)
    trace_id: str
    media_type: str
    sha256: str
    size: int
    rel_path: str
    tier_policy: TierPolicy
    truncated: bool = False
