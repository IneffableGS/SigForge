"""M-01 — canonical ``NotificationEvent`` contract.

Notification is a **horizontal observation / human-interaction plane**. It may
observe, route, aggregate, deduplicate, render, deliver and record delivery
evidence. It is NOT an authority plane: it must never grant, compute or imply
certification, authorization, tradability, production eligibility, risk
approval, policy approval or HITL approval.

``P0/P1/P2/P3`` are **Human-Disturbance Priority** — how much a human should be
interrupted. They are NOT ``SEV1/SEV2/SEV3``, which remain the Business /
Operational Severity scale owned by ``sigforge.layer5_execution.ops``. The two
scales coexist; there is no implicit ``P1 == SEV1`` mapping anywhere.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

SCHEMA_VERSION = 1

# Human-Disturbance Priority. Ordered by amount of human interruption.
P0 = "P0"
P1 = "P1"
P2 = "P2"
P3 = "P3"
HUMAN_PRIORITIES: tuple[str, ...] = (P0, P1, P2, P3)

# Lower rank = more disturbing. Used for escalation/recovery comparisons.
PRIORITY_RANK: dict[str, int] = {priority: rank for rank, priority in enumerate(HUMAN_PRIORITIES)}

#: Priorities that interrupt a human immediately. ``P3`` is recorded but is not
#: an immediate human alert.
IMMEDIATE_PRIORITIES: frozenset[str] = frozenset({P0, P1, P2})

SOURCES: tuple[str, ...] = ("runtime", "scheduled", "manual", "api")

STATE_HOLD = "hold"
STATE_OPEN = "open"
OPEN_LONG = "open_long"
OPEN_SHORT = "open_short"

OPEN_DIRECTIONS: dict[str, str] = {OPEN_LONG: "long", OPEN_SHORT: "short"}


def rank(priority: str) -> int:
    """Return the human-disturbance rank (0 = P0, most disturbing)."""
    try:
        return PRIORITY_RANK[priority]
    except KeyError as exc:  # pragma: no cover - guarded by callers
        raise ValueError(f"unknown human priority: {priority!r}") from exc


def is_open_state(state: str) -> bool:
    return state == STATE_OPEN or state in OPEN_DIRECTIONS


def open_direction(state: str) -> str | None:
    """Direction of an OPEN state, or ``None`` when the state carries no direction."""
    return OPEN_DIRECTIONS.get(state)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class NotificationEvent:
    """A canonical, read-only observation extracted from business state.

    The event never carries authority-like booleans (``authorized``,
    ``tradable``, ``certified``, ...). When such a fact exists it must be
    referenced through ``evidence_ref`` instead of recomputed here.
    """

    event_type: str
    entity: str
    entity_id: str
    state: str
    source: str
    observed_at_utc: datetime
    human_priority: str = P3
    evidence_ref: str | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("event_type", "entity", "entity_id", "state"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"NotificationEvent.{name} must be a non-empty string")
        if self.source not in SOURCES:
            raise ValueError(f"unknown source: {self.source!r}; expected one of {SOURCES}")
        if self.human_priority not in HUMAN_PRIORITIES:
            raise ValueError(
                f"unknown human_priority: {self.human_priority!r}; "
                f"expected one of {HUMAN_PRIORITIES}"
            )
        if not isinstance(self.schema_version, int) or self.schema_version < 1:
            raise ValueError("NotificationEvent.schema_version must be a positive int")
        object.__setattr__(self, "observed_at_utc", _as_utc(self.observed_at_utc))

    @property
    def has_evidence(self) -> bool:
        return bool(self.evidence_ref and self.evidence_ref.strip())

    @property
    def event_id(self) -> str:
        """Stable, rebuildable business-event identity.

        Derived from the canonical fields only. Delivery concerns — channel,
        attempt number, retry count — must never enter business identity.
        """
        material = json.dumps(
            {
                "event_type": self.event_type,
                "entity": self.entity,
                "entity_id": self.entity_id,
                "state": self.state,
                "observed_at_utc": self.observed_at_utc.isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]

    @property
    def dedup_key(self) -> str:
        """Entity-level identity used by dedup — repeated occurrences share a key."""
        return f"{self.event_type}|{self.entity}:{self.entity_id}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "entity": self.entity,
            "entity_id": self.entity_id,
            "state": self.state,
            "human_priority": self.human_priority,
            "source": self.source,
            "evidence_ref": self.evidence_ref,
            "payload": dict(self.payload),
            "observed_at_utc": self.observed_at_utc.isoformat(),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NotificationEvent:
        return cls(
            event_type=str(data["event_type"]),
            entity=str(data["entity"]),
            entity_id=str(data["entity_id"]),
            state=str(data["state"]),
            source=str(data["source"]),
            observed_at_utc=datetime.fromisoformat(str(data["observed_at_utc"])),
            human_priority=str(data.get("human_priority", P3)),
            evidence_ref=data.get("evidence_ref"),
            payload=dict(data.get("payload") or {}),
            schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
        )
