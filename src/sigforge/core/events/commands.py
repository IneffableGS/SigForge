from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CommandStatus(str, Enum):
    CREATED = "created"
    DISPATCHED = "dispatched"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"


class CommandEnvelope(BaseModel):
    """Imperative command envelope; never stored as an EventStore/Ledger fact."""

    command_id: str = Field(default_factory=_new_id)
    command_type: str
    idempotency_key: str
    issuer: str
    correlation_id: str
    schema_version: str
    causation_id: str | None = None
    issued_at: datetime = Field(default_factory=_utcnow)
    payload: dict[str, Any] = Field(default_factory=dict)
    payload_ref: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_payload_location(self) -> CommandEnvelope:
        if self.payload and self.payload_ref is not None:
            raise ValueError("payload and payload_ref are mutually exclusive")
        return self


class CommandResult(BaseModel):
    """Command lifecycle outcome. Dispatch always terminates at COMPLETED."""

    status: CommandStatus
    ok: bool = True
    reason: str | None = None
    refs: list[str] = Field(default_factory=list)

    @classmethod
    def accepted(cls, *, refs: list[str] | None = None) -> CommandResult:
        return cls(status=CommandStatus.ACCEPTED, ok=True, refs=list(refs or []))

    @classmethod
    def rejected(cls, *, reason: str | None = None) -> CommandResult:
        return cls(status=CommandStatus.REJECTED, ok=False, reason=reason)

    def complete(self) -> CommandResult:
        return self.model_copy(update={"status": CommandStatus.COMPLETED})
