"""Measurement-only Qualification contract (Human Decision 2026-09-26, OPTION A).

This contract is **separate from** the claim-bearing ``QualificationResult``
(``sigforge/contracts/qualification_result.py``): it never carries a ClaimVerdict,
never restates IC/OOS alpha semantics, and never interprets a missing claim-plane
artifact as a PASS.

It proves exactly one thing: a real exchange-fill measurement (round trip) was
observed, canonically bound and economically summarized under the unit's frozen
measurement contract.  It does NOT prove alpha, future profitability, IC edge or
production readiness — those remain owned by the Claim Plane and the Certification
Plane and are explicitly NOT_APPLICABLE criteria here.

Statuses (fail-closed):

    BLOCKED       governance authorization is missing (e.g. no authorized
                  measurement qualification threshold) -> never a pass
    NOT_RUN       the measurement could not be evaluated at all
    NOT_QUALIFIED at least one applicable measurement criterion FAILed
    QUALIFIED     every applicable criterion PASSed AND an authorized threshold
                  is recorded AND every claim-plane criterion is NOT_APPLICABLE

``NOT_RUN`` / ``NOT_APPLICABLE`` / ``BLOCKED`` can never be promoted to ``PASS``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET: Literal["measurement_qualification_result_v1"] = (
    "measurement_qualification_result_v1"
)

APPLICABILITIES = ("MEASUREMENT_ONLY",)
APPLICABILITY_STATES = ("APPLICABLE", "NOT_APPLICABLE")
CRITERION_STATUSES = ("PASS", "FAIL", "NOT_RUN", "NOT_APPLICABLE")
QUALIFICATION_STATUSES = ("QUALIFIED", "NOT_QUALIFIED", "NOT_RUN", "BLOCKED")

#: criteria owned by the Claim Plane — NOT_APPLICABLE for a measurement-only unit
CLAIM_PLANE_CRITERIA = ("oos", "robustness", "replication", "multiplicity")

#: criteria owned by this contract (measurement integrity, no alpha semantics)
MEASUREMENT_CRITERIA = (
    "provenance_binding",
    "measurement_completeness",
    "sample_sufficiency",
    "economic_edge_threshold",
)

ALL_CRITERIA = CLAIM_PLANE_CRITERIA + MEASUREMENT_CRITERIA

MEASUREMENT_QUALIFICATION_RULES_VERSION = "measurement-qualification-v1"

#: Human Decision 2026-09-26 (OPTION A) — the registry token for the applicability
#: authority; the producer records it as an explicit provenance reference.
MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY = (
    "docs/governance/2026-09-26-measurement-only-qualification-decision.md"
)

REASON_THRESHOLD_NOT_AUTHORIZED = "MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED"


class MeasurementQualificationResult(BaseModel):
    """Canonical measurement-only qualification artifact."""

    # extra="forbid" is the M2 Evidence Boundary convention: a fabricated extra field
    # (e.g. a smuggled claim_verdict / claim_status) is rejected, never ignored.
    model_config = ConfigDict(frozen=True, extra="forbid")

    # -- provenance / identity binding ---------------------------------------
    research_unit_ref: str
    research_unit_identity_sha256: str
    research_unit_lock_sha256: str
    hypothesis_ref: str
    hypothesis_mapping_fingerprint: str
    research_run_id: str
    research_result_id: str
    research_evidence_id: str
    dataset_identity_fingerprint: str
    research_dataset_identity_binding_fingerprint: str
    measurement_contract_ref: str
    measurement_source: str
    evidence_role: str

    # -- applicability / criteria / status -----------------------------------
    applicability: Literal["MEASUREMENT_ONLY"]
    applicability_authority: str
    criterion_applicability: dict[str, str]
    criterion_results: dict[str, str]
    qualification_status: Literal["QUALIFIED", "NOT_QUALIFIED", "NOT_RUN", "BLOCKED"]
    block_reasons: tuple[str, ...] = ()
    threshold_authority: str = ""
    #: provenance-only (excluded from the identity payload so the historical
    #: threshold-less BLOCKED artifact stays byte-verifiable): the fingerprint of
    #: the authorized Measurement Qualification threshold artifact in force.
    threshold_fingerprint: str = ""
    #: provenance-only: the authorized aggregate-definition artifact consumed for a
    #: multi-sample evaluation (empty when the single-sample identity is used).
    aggregate_definition: str = ""
    aggregate_fingerprint: str = ""

    # -- measurement observation facts ---------------------------------------
    measurement_observation_identity: str
    sample_count: int
    economic_measurement_summary: dict[str, str]
    authorized_sample_target: int = 0

    # -- producer provenance (never identity-bearing) ------------------------
    rules_version_ref: str = MEASUREMENT_QUALIFICATION_RULES_VERSION
    producer_identity: str = ""
    produced_at_utc: str = ""
    measurement_qualification_result_id: str = ""

    @field_validator(
        "research_unit_ref",
        "hypothesis_ref",
        "measurement_contract_ref",
        "measurement_source",
        "evidence_role",
        "applicability_authority",
        "producer_identity",
        mode="before",
    )
    @classmethod
    def _identifiers(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="measurement_qualification")

    @field_validator(
        "research_unit_identity_sha256",
        "research_unit_lock_sha256",
        "hypothesis_mapping_fingerprint",
        "research_run_id",
        "research_result_id",
        "research_evidence_id",
        "dataset_identity_fingerprint",
        "research_dataset_identity_binding_fingerprint",
        "measurement_observation_identity",
    )
    @classmethod
    def _hex64(cls, value: str) -> str:
        if not is_hex64(value):
            raise ValueError("measurement qualification identities must be 64-char hex")
        return value

    @field_validator("threshold_authority", mode="before")
    @classmethod
    def _threshold_authority(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="threshold_authority")

    @field_validator("threshold_fingerprint", mode="before")
    @classmethod
    def _threshold_fingerprint(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        if not is_hex64(value):
            raise ValueError("threshold_fingerprint must be empty or 64-char lowercase hex")
        return value

    @field_validator("aggregate_fingerprint", mode="before")
    @classmethod
    def _aggregate_fingerprint(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        if not is_hex64(value):
            raise ValueError("aggregate_fingerprint must be empty or 64-char lowercase hex")
        return value

    @field_validator("aggregate_definition", mode="before")
    @classmethod
    def _aggregate_definition(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="aggregate_definition")

    @field_validator("applicability")
    @classmethod
    def _applicability(cls, value: str) -> str:
        if value not in APPLICABILITIES:
            raise ValueError(f"applicability must be one of {APPLICABILITIES}")
        return value

    @field_validator("sample_count", "authorized_sample_target")
    @classmethod
    def _counts(cls, value: int) -> int:
        if value < 0:
            raise ValueError("counts cannot be negative")
        return value

    @field_validator("economic_measurement_summary")
    @classmethod
    def _summary(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            raise ValueError("economic_measurement_summary must be non-empty")
        return {str(key): str(item) for key, item in value.items()}

    @field_validator("criterion_applicability")
    @classmethod
    def _applicability_map(cls, value: dict[str, str]) -> dict[str, str]:
        if set(value) != set(ALL_CRITERIA):
            raise ValueError("criterion_applicability must cover exactly the canonical criteria")
        for name, state in value.items():
            if state not in APPLICABILITY_STATES:
                raise ValueError(f"invalid applicability state for {name}: {state}")
        return dict(value)

    @field_validator("criterion_results")
    @classmethod
    def _result_map(cls, value: dict[str, str]) -> dict[str, str]:
        if set(value) != set(ALL_CRITERIA):
            raise ValueError("criterion_results must cover exactly the canonical criteria")
        for name, state in value.items():
            if state not in CRITERION_STATUSES:
                raise ValueError(f"invalid criterion status for {name}: {state}")
        return dict(value)

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced_at(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    @model_validator(mode="after")
    def _fail_closed_semantics(self) -> "MeasurementQualificationResult":
        # 1. claim-plane criteria can never be applicable here
        for name in CLAIM_PLANE_CRITERIA:
            if self.criterion_applicability[name] != "NOT_APPLICABLE":
                raise ValueError(f"CLAIM_PLANE_CRITERION_NOT_APPLICABLE_REQUIRED:{name}")
            if self.criterion_results[name] != "NOT_APPLICABLE":
                raise ValueError(f"CLAIM_PLANE_CRITERION_NEVER_PASS:{name}")
        # 2. results must agree with applicability
        for name in ALL_CRITERIA:
            applicable = self.criterion_applicability[name] == "APPLICABLE"
            state = self.criterion_results[name]
            if not applicable and state != "NOT_APPLICABLE":
                raise ValueError(f"INAPPLICABLE_CRITERION_HAS_RESULT:{name}:{state}")
            if applicable and state == "NOT_APPLICABLE":
                raise ValueError(f"APPLICABLE_CRITERION_MARKED_NOT_APPLICABLE:{name}")
        applicable_criteria = [
            name for name in MEASUREMENT_CRITERIA
            if self.criterion_applicability[name] == "APPLICABLE"
        ]
        statuses = {name: self.criterion_results[name] for name in applicable_criteria}
        # 2b. without an authorized threshold the threshold-dependent criteria can
        #     never be PASS (no threshold may be invented by a producer)
        if not self.threshold_authority:
            for name in ("sample_sufficiency", "economic_edge_threshold"):
                if self.criterion_results.get(name) == "PASS":
                    raise ValueError(f"PASS_WITHOUT_AUTHORIZED_THRESHOLD:{name}")
        # 2c. an authorized threshold must be traceable by fingerprint
        if bool(self.threshold_authority) != bool(self.threshold_fingerprint):
            raise ValueError("THRESHOLD_AUTHORITY_AND_FINGERPRINT_MUST_BE_PAIRED")
        # 2d. a consumed aggregate definition must be traceable too
        if bool(self.aggregate_definition) != bool(self.aggregate_fingerprint):
            raise ValueError("AGGREGATE_DEFINITION_AND_FINGERPRINT_MUST_BE_PAIRED")
        # 3. QUALIFIED is only reachable with an authorized threshold and all PASS
        if self.qualification_status == "QUALIFIED":
            if not self.threshold_authority:
                raise ValueError("QUALIFIED_WITHOUT_AUTHORIZED_THRESHOLD")
            if self.block_reasons:
                raise ValueError("QUALIFIED_WITH_BLOCK_REASONS")
            if not applicable_criteria:
                raise ValueError("QUALIFIED_WITHOUT_APPLICABLE_CRITERIA")
            if any(state != "PASS" for state in statuses.values()):
                raise ValueError("QUALIFIED_WITHOUT_ALL_APPLICABLE_PASS")
        # 4. BLOCKED / NOT_RUN must state why
        if self.qualification_status in ("BLOCKED", "NOT_RUN") and not self.block_reasons:
            raise ValueError(f"{self.qualification_status}_WITHOUT_BLOCK_REASONS")
        # 5. NOT_QUALIFIED must be justified by an actual FAIL
        if self.qualification_status == "NOT_QUALIFIED" and "FAIL" not in statuses.values():
            raise ValueError("NOT_QUALIFIED_WITHOUT_FAIL")
        # 6. id binding
        expected = fingerprint(self.canonical_payload())
        if self.measurement_qualification_result_id and (
            self.measurement_qualification_result_id != expected
        ):
            raise ValueError(
                "measurement_qualification_result_id must equal the canonical fingerprint"
            )
        object.__setattr__(
            self, "measurement_qualification_result_id", expected
        )
        return self

    def canonical_payload(self) -> dict[str, Any]:
        """Identity-bearing payload (producer metadata and time are excluded)."""
        payload = {
            "fingerprint_target": FINGERPRINT_TARGET,
            "applicability": self.applicability,
            "applicability_authority": self.applicability_authority,
            "authorized_sample_target": self.authorized_sample_target,
            "block_reasons": list(self.block_reasons),
            "criterion_applicability": dict(sorted(self.criterion_applicability.items())),
            "criterion_results": dict(sorted(self.criterion_results.items())),
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "economic_measurement_summary": dict(sorted(self.economic_measurement_summary.items())),
            "evidence_role": self.evidence_role,
            "hypothesis_mapping_fingerprint": self.hypothesis_mapping_fingerprint,
            "hypothesis_ref": self.hypothesis_ref,
            "measurement_contract_ref": self.measurement_contract_ref,
            "measurement_observation_identity": self.measurement_observation_identity,
            "measurement_source": self.measurement_source,
            "qualification_status": self.qualification_status,
            "research_dataset_identity_binding_fingerprint": (
                self.research_dataset_identity_binding_fingerprint
            ),
            "research_evidence_id": self.research_evidence_id,
            "research_result_id": self.research_result_id,
            "research_run_id": self.research_run_id,
            "research_unit_identity_sha256": self.research_unit_identity_sha256,
            "research_unit_lock_sha256": self.research_unit_lock_sha256,
            "research_unit_ref": self.research_unit_ref,
            "rules_version_ref": self.rules_version_ref,
            "sample_count": self.sample_count,
            "threshold_authority": self.threshold_authority,
        }
        # Conditional additive identity keys (the same discipline as the T4
        # declaration's optional measurement_direction): omitted when absent so
        # every historical artifact keeps its exact byte-identity, present when an
        # authorized aggregate definition was consumed.
        if self.aggregate_definition:
            payload["aggregate_definition"] = self.aggregate_definition
            payload["aggregate_fingerprint"] = self.aggregate_fingerprint
        return payload

    @property
    def qualification_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())
