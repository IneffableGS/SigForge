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
