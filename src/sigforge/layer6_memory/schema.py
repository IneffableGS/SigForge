from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class MemoryKind(StrEnum):
    SHORT = "short"
    LONG = "long"
    STRATEGY = "strategy"
    EXPERIENCE = "experience"
    REFLECTION = "reflection"
    TRADE = "trade"
    RESEARCH = "research"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MemoryDoc(BaseModel):
    kind: MemoryKind
    text: str
    symbol: str = ""
    doc_id: str = Field(default_factory=lambda: uuid4().hex)
    metadata: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utcnow)
