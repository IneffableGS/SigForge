"""CertificationDecision - the single final certification authority record."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from sigforge.contracts.canonical_serialization import fingerprint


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
    certification_input_fingerprint: str = ""

    @field_validator(
        "evidence_fingerprint",
        "decision_fingerprint",
        "certification_input_fingerprint",
    )
    @classmethod
    def _hex64(cls, value: str) -> str:
        if value == "":
            return value
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("fingerprint must be a 64-char lowercase hex sha256")
        return value

    def decision_ref(self) -> str:
        return f"{self.decision_id}:{self.decision_fingerprint}"

    def canonical_payload(self) -> dict:
        """Canonical decision content; timestamp and derived ids are excluded."""
        return {
            "fingerprint_target": "certification_decision_v1",
            "candidate_id": self.candidate_id,
            "research_run_id": self.research_run_id,
            "hypothesis_id": self.hypothesis_id,
            "decision": self.decision,
            "decision_reason": self.decision_reason,
            "criteria_results": dict(sorted(self.criteria_results.items())),
            "evidence_fingerprint": self.evidence_fingerprint,
            "certification_rules_version": self.certification_rules_version,
            "certification_input_fingerprint": self.certification_input_fingerprint,
        }

    @property
    def computed_decision_id(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def computed_decision_fingerprint(self) -> str:
        return fingerprint(
            {
                "fingerprint_target": "certification_decision_integrity_v1",
                "decision_id": self.decision_id,
                "decision": self.decision,
                "criteria_results": dict(sorted(self.criteria_results.items())),
            }
        )

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)
