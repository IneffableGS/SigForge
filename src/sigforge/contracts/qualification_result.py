"""Canonical QualificationResult contract (DEC-CERTAUTH lineage, HG-QR-01..09).

Research Qualification is a separate plane from Certification (B2/B3):

* producer assembles and verifies existing research artifacts; it never
  invents alpha evidence or redefines statistical semantics
* ``qualification_status`` minimal set: NOT_RUN / QUALIFIED / NOT_QUALIFIED /
  INSUFFICIENT (INSUFFICIENT justified by existing ClaimStatus.INSUFFICIENT)
* QUALIFIED requires: locked research unit (lock sha256 present),
  claim status CLAIMED, and all four qualification-backed criteria PASS
* fingerprint target: ``qualification_result_v1``;
  ``result_id == qualification_result_fingerprint ==
    SHA256(canonical serialized sealed QualificationResult payload)``
* ``produced_at_utc`` / ``rules_version_ref`` are metadata and excluded from
  the fingerprint payload (EvidencePackage convention)

Identity is independent: the QualificationResult fingerprint is NOT the
EvidencePackage fingerprint, NOT a CertificationDecision fingerprint and NOT
a candidate identity.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

FINGERPRINT_TARGET: Literal["qualification_result_v1"] = "qualification_result_v1"

QUALIFICATION_STATUSES = ("NOT_RUN", "QUALIFIED", "NOT_QUALIFIED", "INSUFFICIENT")
CRITERION_STATUSES = ("PASS", "FAIL", "NOT_RUN")
QUALIFICATION_CRITERIA = ("oos", "robustness", "replication", "multiplicity")


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_hex64(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


class CriterionArtifactRef(BaseModel):
    """Reference to one unit-level frozen qualification artifact."""

    model_config = ConfigDict(frozen=True)

    ref: str
    sha256: str


class QualificationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    # -- provenance / identity binding ---------------------------------------
    research_unit_ref: str
    research_unit_identity_sha256: str
    research_unit_lock_sha256: str = ""
    hypothesis_ref: str
    evaluation_contract_ref: str
    claim_verdict_fingerprint: str
    claim_status: Literal["CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED", "NOT_APPLICABLE"]

    # -- qualification content -------------------------------------------------
    criterion_artifacts: dict[str, CriterionArtifactRef] = {}
    criterion_results: dict[str, str]
    qualification_status: Literal[
        "NOT_RUN", "QUALIFIED", "NOT_QUALIFIED", "INSUFFICIENT"
    ]
    evidence_refs: dict[str, str] = {}

    # -- producer provenance ---------------------------------------------------
    producer_identity: str
    produced_at_utc: str = ""
    rules_version_ref: str = "qual-v1"

    @field_validator(
        "research_unit_identity_sha256",
        "research_unit_lock_sha256",
        "claim_verdict_fingerprint",
    )
    @classmethod
    def _hex64(cls, value: str) -> str:
        if value and not _is_hex64(value):
            raise ValueError("sha256 fields must be empty or 64-char lowercase hex")
        return value

    @field_validator(
        "research_unit_ref", "hypothesis_ref", "evaluation_contract_ref", "producer_identity"
    )
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("provenance fields must be non-empty")
        return value

    @field_validator("criterion_results")
    @classmethod
    def _criterion_values(cls, value: dict[str, str]) -> dict[str, str]:
        for name, status in value.items():
            if name not in QUALIFICATION_CRITERIA:
                raise ValueError(f"unknown qualification criterion: {name}")
            if status not in CRITERION_STATUSES:
                raise ValueError(f"invalid criterion status: {status}")
        return value

    # -- canonical identity ------------------------------------------------------

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "research_unit_ref": self.research_unit_ref,
            "research_unit_identity_sha256": self.research_unit_identity_sha256,
            "research_unit_lock_sha256": self.research_unit_lock_sha256,
            "hypothesis_ref": self.hypothesis_ref,
            "evaluation_contract_ref": self.evaluation_contract_ref,
            "claim_verdict_fingerprint": self.claim_verdict_fingerprint,
            "claim_status": self.claim_status,
            "criterion_artifacts": {
                name: {"ref": ref.ref, "sha256": ref.sha256}
                for name, ref in sorted(self.criterion_artifacts.items())
            },
            "criterion_results": dict(sorted(self.criterion_results.items())),
            "qualification_status": self.qualification_status,
            "evidence_refs": dict(sorted(self.evidence_refs.items())),
            "producer_identity": self.producer_identity,
        }

    @property
    def qualification_result_fingerprint(self) -> str:
        return sha256_hex(canonical_json(self.canonical_payload()))

    @property
    def result_id(self) -> str:
        return self.qualification_result_fingerprint

    # -- persistence --------------------------------------------------------------

    def save(self, path: Any) -> Any:
        from pathlib import Path as _Path

        target = _Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(f"refusing to overwrite qualification result: {target}")
        doc = {"kind": "qualification_result", "result": self.model_dump(mode="json")}
        target.write_text(json.dumps(doc, sort_keys=True, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: Any) -> "QualificationResult":
        from pathlib import Path as _Path

        doc = json.loads(_Path(path).read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("kind") != "qualification_result":
            raise ValueError(f"not a QualificationResult artifact: {path}")
        return cls.model_validate(doc["result"])
