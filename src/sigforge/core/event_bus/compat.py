from __future__ import annotations

from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope


def to_envelope(event: Event | EventEnvelope) -> EventEnvelope:
    if isinstance(event, EventEnvelope):
        return event
    return EventEnvelope.from_legacy(event)


def to_legacy(event: Event | EventEnvelope) -> Event:
    if isinstance(event, Event):
        return event
    return event.to_legacy_event()
