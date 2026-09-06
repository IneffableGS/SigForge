"""Research Signal Advisory proposal contract (advisory-only, evidence-bound)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ResearchSignalProposal(BaseModel):
    proposal_id: str
    analysis_id: str
    unit_ref: str | None = None
    symbol: str
    direction: Literal["long", "short", "exit"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    artifact_fingerprint: str
    artifact_type: str
    generated_at_utc: datetime
    expires_at_utc: datetime
    advisory: Literal[True] = True
    version: int = 1

    @field_validator("artifact_fingerprint")
    @classmethod
    def _fingerprint_hex(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError(
                "artifact_fingerprint must be a 64-char lowercase hex sha256"
            )
        return value


def proposal_fingerprint(p: ResearchSignalProposal) -> str:
    """Proposal content identity (excludes version; approvals bind version)."""
    payload = p.model_dump(mode="json", exclude={"version"})
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_expired(p: ResearchSignalProposal, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return p.expires_at_utc <= now
