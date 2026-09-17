"""Canonical sealed EvidencePackage (DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015).

Identity contract locked by the 2026-09-16 Human Gate:

* ``package_id == evidence_fingerprint``
* ``evidence_fingerprint = SHA256(canonical sealed EvidencePackage payload)``
* canonical payload: sorted-key JSON, deterministic scalar representation,
  serialization-independent (whitespace / key ordering never changes the hash)
* ``produced_at_utc`` / ``rules_version_ref`` are artifact metadata and are
  intentionally EXCLUDED from the fingerprint payload
* ``fingerprint_target`` IS included, so a future fingerprint semantic change
  (new rules_version / governance decision) yields a different namespace

Qualification boundary (approved fail-closed semantics):

* ``qualification_result_ref`` empty or unverifiable means the
  qualification-backed criteria can never be PASS (enforced by the
  Certification Authority, not by the producer)
* ``claim_verdict_ref`` is provenance-only and can never auto-convert into
  qualification or certification
* a ClaimVerdict is never treated as a QualificationResult
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

FINGERPRINT_TARGET: Literal["sealed_evidence_package_v1"] = "sealed_evidence_package_v1"

_HEX64_LENGTH = 64


def canonical_json(payload: dict[str, Any]) -> str:
    """Deterministic canonical JSON encoding (sorted keys, tight separators)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_hex64(value: str) -> bool:
    return len(value) == _HEX64_LENGTH and all(c in "0123456789abcdef" for c in value)


class EvidencePackage(BaseModel):
    """Immutable sealed input for the unique Certification Authority."""

    model_config = ConfigDict(frozen=True)

    # -- identity -----------------------------------------------------------
    research_run_id: str
    hypothesis_id: str
    candidate_id: str
    research_unit_id: str = ""
    preregistration_lock_sha256: str = ""

    # -- evidence -----------------------------------------------------------
    measurement_source: str
    window_returns_source: str
    alpha_validation_trace_ids: tuple[str, ...]
    dataset_fingerprint: str
    evidence_gate_passed: bool
    sample_count: int
    net_edge_bps: float
    net_ci_low_bps: float
    horizon: int = 0

    # -- qualification / claim provenance (references only) -----------------
    qualification_result_ref: str = ""
    evaluation_contract_ref: str = ""
    claim_verdict_ref: str = ""
    # producer-declared qualification-backed criteria claims. The authority
    # forces these to NOT_RUN when qualification_result_ref is unverifiable;
    # they are part of the canonical payload (fingerprint-relevant).
    qualification_criteria_claims: dict[str, str] = {}

    # -- producer provenance -------------------------------------------------
    producer_identity: str
    produced_at_utc: str = ""
    rules_version_ref: str = "cert-v1"

    @field_validator("research_run_id", "hypothesis_id", "candidate_id", "producer_identity")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("identity fields must be non-empty")
        return value

    @field_validator("measurement_source")
    @classmethod
    def _measured_only(cls, value: str) -> str:
        if value != "measured":
            raise ValueError("EvidencePackage requires measurement_source == 'measured'")
        return value

    @field_validator("window_returns_source", "alpha_validation_trace_ids")
    @classmethod
    def _evidence_refs_present(cls, value: Any) -> Any:
        if not value:
            raise ValueError("evidence references must be non-empty")
        return value

    @field_validator("dataset_fingerprint")
    @classmethod
    def _dataset_fingerprint_hex64(cls, value: str) -> str:
        if not _is_hex64(value):
            raise ValueError("dataset_fingerprint must be 64-char lowercase hex sha256")
        return value

    @field_validator("preregistration_lock_sha256")
    @classmethod
    def _lock_sha256_optional(cls, value: str) -> str:
        if value and not _is_hex64(value):
            raise ValueError("preregistration_lock_sha256 must be empty or 64-char hex")
        return value

    @field_validator("sample_count")
    @classmethod
    def _positive_samples(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("sample_count must be positive")
        return value

    # -- canonical identity ---------------------------------------------------

    def canonical_payload(self) -> dict[str, Any]:
        """Certification-relevant content. Metadata-only fields are excluded."""
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "research_run_id": self.research_run_id,
            "hypothesis_id": self.hypothesis_id,
            "candidate_id": self.candidate_id,
            "research_unit_id": self.research_unit_id,
            "preregistration_lock_sha256": self.preregistration_lock_sha256,
            "measurement_source": self.measurement_source,
            "window_returns_source": self.window_returns_source,
            "alpha_validation_trace_ids": sorted(self.alpha_validation_trace_ids),
            "dataset_fingerprint": self.dataset_fingerprint,
            "evidence_gate_passed": self.evidence_gate_passed,
            "sample_count": self.sample_count,
            "net_edge_bps": self.net_edge_bps,
            "net_ci_low_bps": self.net_ci_low_bps,
            "horizon": self.horizon,
            "qualification_result_ref": self.qualification_result_ref,
            "evaluation_contract_ref": self.evaluation_contract_ref,
            "claim_verdict_ref": self.claim_verdict_ref,
            "qualification_criteria_claims": dict(
                sorted(self.qualification_criteria_claims.items())
            ),
            "producer_identity": self.producer_identity,
        }

    @property
    def evidence_fingerprint(self) -> str:
        """Canonical content digest == package identity (approved contract)."""
        return sha256_hex(canonical_json(self.canonical_payload()))

    @property
    def package_id(self) -> str:
        return self.evidence_fingerprint

    # -- authority payload -----------------------------------------------------

    def mechanical_checks(self) -> dict[str, bool]:
        """Mechanically recomputable checks (never producer-declared)."""
        return {
            "fingerprints_valid": _is_hex64(self.dataset_fingerprint),
            "evidence_refs_resolved": bool(self.alpha_validation_trace_ids)
            and bool(self.window_returns_source.strip()),
            "provenance_complete": bool(self.producer_identity.strip())
            and bool(self.research_run_id.strip())
            and bool(self.hypothesis_id.strip())
            and bool(self.candidate_id.strip()),
            "evidence_gate_passed": self.evidence_gate_passed,
        }

    def criteria_for_authority(self, claims: dict[str, str] | None = None) -> dict[str, str]:
        """Combine mechanical integrity results with declared claims.

        ``claims`` may only carry the qualification-backed criteria; the
        authority still forces them to NOT_RUN when the qualification
        reference is absent/unverifiable.
        """
        checks = self.mechanical_checks()
        integrity = "PASS" if all(checks.values()) else "FAIL"
        merged: dict[str, str] = {
            "evidence_integrity": integrity,
            "provenance_integrity": integrity,
        }
        for name, value in sorted((claims or self.qualification_criteria_claims).items()):
            if name in merged:
                raise ValueError(f"criteria '{name}' is mechanically derived and cannot be declared")
            merged[name] = value
        return merged

    def to_authority_package(self, claims: dict[str, str] | None = None) -> dict[str, Any]:
        """Sealed input dict for ``evaluate_certification``."""
        return {
            "evidence_fingerprint": self.evidence_fingerprint,
            "candidate_id": self.candidate_id,
            "research_run_id": self.research_run_id,
            "hypothesis_id": self.hypothesis_id,
            "qualification_result_ref": self.qualification_result_ref,
            "criteria": self.criteria_for_authority(claims),
            "numbers": {
                "net_ci_low_bps": self.net_ci_low_bps,
                "sample_count": self.sample_count,
                "net_edge_bps": self.net_edge_bps,
            },
            "mechanical_checks": self.mechanical_checks(),
        }

    # -- persistence -----------------------------------------------------------

    def save(self, path: Any) -> Any:
        from pathlib import Path as _Path

        target = _Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(f"refusing to overwrite evidence package: {target}")
        doc = {"kind": "evidence_package", "package": self.model_dump(mode="json")}
        target.write_text(json.dumps(doc, sort_keys=True, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: Any) -> "EvidencePackage":
        from pathlib import Path as _Path

        doc = json.loads(_Path(path).read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("kind") != "evidence_package":
            raise ValueError(f"not an EvidencePackage artifact: {path}")
        return cls.model_validate(doc["package"])
