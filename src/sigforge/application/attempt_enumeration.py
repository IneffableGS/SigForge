"""RG-05 Attempt Enumeration (Strict Fixed Grid governance).

Turns a fully declared search space into a deterministic, fingerprinted
enumeration of pre-registered attempts.

Fail-closed rules:

* a declared family without cells (or a family x asset combination without
  cells) means the search space is INCOMPLETE -> status BLOCKED, attempt
  count 0, and explicit MISSING_DECISIONS (never auto-filled)
* duplicate attempt identities inside the enumeration are rejected
* the enumeration binds research_unit / spec / admission / dataset identity
  (LOCK-time fields); the ledger consumes this binding to reject any
  attempt outside the enumeration
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.research_attempt import (
    ResearchAttempt,
    canonical_json,
    sha256_hex,
)

FINGERPRINT_TARGET: Literal["attempt_enumeration_v1"] = "attempt_enumeration_v1"


class EnumerationError(ValueError):
    """Raised for duplicate attempt identities inside one enumeration."""


class DeclaredSearchSpace(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    evaluation_contract_ref: str
    spec_sha256: str
    admission_sha256: str
    dataset_fingerprint: str
    families: tuple[str, ...]
    assets: tuple[str, ...]
    label_horizons: tuple[int, ...]
    transformations: tuple[str, ...] = ("identity",)
    conditioning: tuple[str, ...] = ("none",)
    cells: tuple[dict[str, Any], ...]

    @field_validator("spec_sha256", "admission_sha256", "dataset_fingerprint")
    @classmethod
    def _hex64(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("sha256 fields must be 64-char lowercase hex")
        return value

    @field_validator("families", "assets", "label_horizons")
    @classmethod
    def _non_empty(cls, value: tuple) -> tuple:
        if not value:
            raise ValueError("declared search space axes must be non-empty")
        return value


class EnumerationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    evaluation_contract_ref: str
    spec_sha256: str
    admission_sha256: str
    dataset_fingerprint: str
    attempts: tuple[ResearchAttempt, ...]
    attempt_ids: tuple[str, ...]
    attempt_count: int
    enumeration_fingerprint: str
    status: Literal["COMPLETE", "BLOCKED"]
    search_space_status: Literal["COMPLETE", "INCOMPLETE"]
    missing_decisions: tuple[str, ...] = ()
    multiplicity_tests_conducted: int = 0
    multiplicity_correction_required: bool = False
    multiplicity_correction_method: None = None  # OPEN - Human must declare
    multiplicity_status: Literal["NOT_REQUIRED", "BLOCKED"] = "NOT_REQUIRED"

    @property
    def declared_attempt_count(self) -> int:
        return self.attempt_count


def build_attempt(space: DeclaredSearchSpace, cell: dict[str, Any]) -> ResearchAttempt:
    """Build one ResearchAttempt from a fully-specified declared cell."""
    return ResearchAttempt(
        research_unit_ref=space.research_unit_ref,
        evaluation_contract_ref=space.evaluation_contract_ref,
        asset=str(cell["asset"]),
        family=str(cell["family"]),
        feature_set={str(k): str(v) for k, v in dict(cell.get("feature_set", {})).items()},
        parameterization={
            str(k): str(v) for k, v in dict(cell.get("parameterization", {})).items()
        },
        transformation=str(cell.get("transformation", "identity")),
        conditioning_or_regime=str(cell.get("conditioning_or_regime", "none")),
        label_horizon=int(cell["label_horizon"]),
        dataset_instance_ref=space.dataset_fingerprint,
        preregistration_ref=space.spec_sha256,
        spec_sha256=space.spec_sha256,
        admission_sha256=space.admission_sha256,
    )


def _missing_decisions(space: DeclaredSearchSpace, cells: tuple[dict[str, Any], ...]) -> list[str]:
    """Strict-grid completeness: every family x asset needs a declared cell."""
    missing: list[str] = []
    seen_pairs = {
        (str(c.get("family")), str(c.get("asset"))) for c in cells
    }
    for family in space.families:
        if not any(str(c.get("family")) == family for c in cells):
            missing.append(f"parameter grid for family {family}")
            continue
        for asset in space.assets:
            if (family, asset) not in seen_pairs:
                missing.append(f"parameter grid for family {family} x asset {asset}")
    return sorted(missing)


def enumerate_attempts(space: DeclaredSearchSpace) -> "EnumerationResult":
    cells = space.cells
    missing = _missing_decisions(space, cells)

    attempts: list[ResearchAttempt] = []
    seen: set[str] = set()
    for cell in cells:
        attempt = build_attempt(space, cell)
        if attempt.attempt_id in seen:
            raise EnumerationError(
                f"DUPLICATE_ATTEMPT_IDENTITY:{attempt.attempt_id}"
            )
        seen.add(attempt.attempt_id)
        attempts.append(attempt)

    attempts.sort(key=lambda a: a.attempt_id)
    attempt_ids = tuple(a.attempt_id for a in attempts)

    # Declared cells are ALWAYS enumerated and fingerprinted (so that
    # incomplete/blocked enumerations remain fully auditable); the BLOCKED
    # status is what prevents downstream use.
    status = "BLOCKED" if missing else "COMPLETE"
    search_space_status = "INCOMPLETE" if missing else "COMPLETE"
    fingerprint_payload = {
        "fingerprint_target": FINGERPRINT_TARGET,
        "research_unit_ref": space.research_unit_ref,
        "evaluation_contract_ref": space.evaluation_contract_ref,
        "spec_sha256": space.spec_sha256,
        "admission_sha256": space.admission_sha256,
        "dataset_fingerprint": space.dataset_fingerprint,
        "families": sorted(space.families),
        "assets": sorted(space.assets),
        "label_horizons": sorted(space.label_horizons),
        "search_space_status": search_space_status,
        "attempt_ids": list(attempt_ids),
        "missing_decisions": missing,
    }
    fingerprint = sha256_hex(canonical_json(fingerprint_payload))
    return EnumerationResult(
        research_unit_ref=space.research_unit_ref,
        evaluation_contract_ref=space.evaluation_contract_ref,
        spec_sha256=space.spec_sha256,
        admission_sha256=space.admission_sha256,
        dataset_fingerprint=space.dataset_fingerprint,
        attempts=tuple(attempts),
        attempt_ids=attempt_ids,
        attempt_count=len(attempts),
        enumeration_fingerprint=fingerprint,
        status=status,  # type: ignore[arg-type]
        search_space_status=search_space_status,  # type: ignore[arg-type]
        missing_decisions=tuple(missing),
        multiplicity_tests_conducted=len(attempts),
        multiplicity_correction_required=len(attempts) > 1,
        multiplicity_correction_method=None,  # OPEN - Human must declare
        multiplicity_status="BLOCKED" if len(attempts) > 1 else "NOT_REQUIRED",
    )


def check_closed_revival(
    enumeration: EnumerationResult,
    *,
    closed_experiments: list[dict[str, Any]],
) -> "RevivalVerdict":  # noqa: F821 - function-local class
    """Reject enumerations whose declared cells match a CLOSED experiment.

    Identity match alone is sufficient to reject: a legitimately NEW research
    construction requires a NEW preregistration identity, not just different
    bookkeeping around the same triple.
    """
    from dataclasses import dataclass, field

    @dataclass(frozen=True)
    class RevivalVerdict:
        ok: bool
        reasons: tuple[str, ...] = field(default=())

    reasons: list[str] = []
    # conservative (fail-closed) match: family x asset x horizon
    for closed in closed_experiments or []:
        key = (
            str(closed.get("family", "")),
            str(closed.get("asset", "")),
            int(closed.get("horizon", 0) or 0),
        )
        for attempt in enumeration.attempts:
            attempt_key = (
                attempt.family,
                attempt.asset,
                attempt.label_horizon,
            )
            if attempt_key == key:
                reasons.append(
                    f"CLOSED_EXPERIMENT_REVIVAL:{attempt.attempt_id}"
                )
    return RevivalVerdict(ok=not reasons, reasons=tuple(reasons))
