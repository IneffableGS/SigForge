from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ResearchEvidence(BaseModel):
    """研究证据合同。状态机 M1 不做。"""

    evidence_id: str
    symbol: str
    asof: datetime
    summary: str
    sources: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extensions: dict[str, Any] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    live_gap: str = Field(default=chr(34)+chr(34))
    data_period: str = Field(default=chr(34)+chr(34))
