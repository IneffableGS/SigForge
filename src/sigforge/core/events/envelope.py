from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field, model_validator

from sigforge.core.events.base import Event


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EventEnvelope(BaseModel):
    """Versioned domain-event envelope with legacy Event compatibility."""

    event_id: str = Field(default_factory=_new_id)
    event_type: str
    occurred_at: datetime = Field(default_factory=_utcnow)
    correlation_id: str
    causation_id: str | None = None
    producer: str
    plane: str | None = None
    schema_version: str
    aggregate_type: str | None = None
    aggregate_id: str | None = None
    sequence: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    payload_ref: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_payload_location(self) -> EventEnvelope:
        if self.payload and self.payload_ref is not None:
            raise ValueError("payload and payload_ref are mutually exclusive")
        return self

    def to_legacy_event(self) -> Event:
        return Event(
            event_id=self.event_id,
            event_type=self.event_type,
            trace_id=self.correlation_id,
            source=self.producer,
            timestamp=self.occurred_at,
            payload=self.payload,
        )

    @classmethod
    def from_legacy(cls, event: Event) -> EventEnvelope:
        return cls(
            event_id=event.event_id,
            event_type=event.event_type,
            occurred_at=event.timestamp,
            correlation_id=event.trace_id,
            producer=event.source,
            schema_version="legacy",
            payload=event.payload,
        )
