"""Research Attempt canonical identity (RG-05, Human Gate 2026-09-17).

An Attempt = one fully-specified, pre-registered evaluation cell:

    asset x family x feature_set x parameterization x transformation
    x conditioning/regime x label_horizon x dataset/window instance
    (bound to research_unit_ref + evaluation_contract_ref)

Identity rules (repository-constrained):

* ``attempt_id == SHA256(canonical serialized identity payload)``
* ``status`` is lifecycle state and is NOT part of the identity payload
* ``produced_at_utc`` / ``producer_identity`` are metadata and excluded
* identities are independent from QualificationResult / EvidencePackage /
  CertificationDecision fingerprints

Closed-experiment protection: an attempt whose identity matches a historical
closed experiment must be rejected upstream (see
``attempt_enumeration.check_closed_revival``).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

FINGERPRINT_TARGET: Literal["research_attempt_v1"] = "research_attempt_v1"

ATTEMPT_STATUSES = ("DECLARED", "EXECUTED", "PASSED", "FAILED", "BLOCKED")


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_hex64(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


class ResearchAttempt(BaseModel):
    model_config = ConfigDict(frozen=True)

    # -- identity-bearing dimensions -------------------------------------------
    research_unit_ref: str
    evaluation_contract_ref: str
    asset: str
    family: str
    feature_set: dict[str, str]
    parameterization: dict[str, str]
    transformation: str = "identity"
    conditioning_or_regime: str = "none"
    label_horizon: int
    dataset_instance_ref: str

    # -- governance binding (identity-bearing) ---------------------------------
    preregistration_ref: str = ""
    spec_sha256: str = ""
    admission_sha256: str = ""

    # -- lifecycle (NOT part of identity) --------------------------------------
    status: Literal["DECLARED", "EXECUTED", "PASSED", "FAILED", "BLOCKED"] = "DECLARED"
    produced_at_utc: str = ""
    producer_identity: str = "rg05-governance"

    @field_validator(
        "research_unit_ref", "evaluation_contract_ref", "asset", "family", "dataset_instance_ref"
    )
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("attempt identity fields must be non-empty")
        return value

    @field_validator("spec_sha256", "admission_sha256")
    @classmethod
    def _hex64_optional(cls, value: str) -> str:
        if value and not _is_hex64(value):
            raise ValueError("sha256 fields must be empty or 64-char lowercase hex")
        return value

    @field_validator("label_horizon")
    @classmethod
    def _positive_horizon(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("label_horizon must be positive")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "research_unit_ref": self.research_unit_ref,
            "evaluation_contract_ref": self.evaluation_contract_ref,
            "asset": self.asset,
            "family": self.family,
            "feature_set": dict(sorted(self.feature_set.items())),
            "parameterization": dict(sorted(self.parameterization.items())),
            "transformation": self.transformation,
            "conditioning_or_regime": self.conditioning_or_regime,
            "label_horizon": self.label_horizon,
            "dataset_instance_ref": self.dataset_instance_ref,
            "preregistration_ref": self.preregistration_ref,
            "spec_sha256": self.spec_sha256,
            "admission_sha256": self.admission_sha256,
        }

    @property
    def attempt_id(self) -> str:
        return sha256_hex(canonical_json(self.canonical_payload()))

    def manifest(self) -> dict[str, Any]:
        doc = self.model_dump(mode="json")
        doc["attempt_id"] = self.attempt_id
        return doc
