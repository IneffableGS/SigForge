from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Event(BaseModel):
    """Envelope for every cross-layer message on the EventBus."""

    event_id: str = Field(default_factory=_new_id)
    event_type: str
    trace_id: str
    source: str
    timestamp: datetime = Field(default_factory=_utcnow)
    payload: dict = Field(default_factory=dict)
