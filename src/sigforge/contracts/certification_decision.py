"""CertificationDecision - the single final certification authority record."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CertificationDecision(BaseModel):
    candidate_id: str
    research_run_id: str
    hypothesis_id: str
    decision: Literal["CERTIFIED", "NOT_CERTIFIED", "INVALID"]
    decision_reason: str
    criteria_results: dict[str, Literal["PASS", "FAIL", "NOT_RUN", "INVALID"]]
    evidence_fingerprint: str
    certification_rules_version: str
    decision_id: str
    decision_fingerprint: str
    decision_timestamp_utc: datetime

    @field_validator("evidence_fingerprint", "decision_fingerprint")
    @classmethod
    def _hex64(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("fingerprint must be a 64-char lowercase hex sha256")
        return value

    def decision_ref(self) -> str:
        return f"{self.decision_id}:{self.decision_fingerprint}"

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)
