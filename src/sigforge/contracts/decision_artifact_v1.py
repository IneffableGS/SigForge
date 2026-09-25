"""DecisionArtifact-v1 contract surface (RCS-15B / Human Decision D-JEV-09-P1).

A DecisionArtifact records ONE immutable observation produced by a decision-support
model (Jev) over a FROZEN input state, together with the fingerprints and
canonicalizers that make that observation reproducible and comparable.

Separations that must never be collapsed (constitution §B, D-JEV-09-P1 §9):

    DecisionArtifact != ResearchResult
    DecisionArtifact != ResearchEvidence
    DecisionArtifact != QualificationResult
    Jev observation  != ResearchEvidence != QualificationResult != Candidate

This module builds NO shortcut: it cannot produce, promote or qualify anything.
A later phase may attach a ``decision_fingerprint`` as an evidence REFERENCE to a
ResearchEvidence that was built from a real LOCKED research unit; that attachment
is not implemented here and is not authorized yet (D-JEV-12 = NOT AUTHORIZED).

FORBIDDEN (inherited verbatim from the frozen ForecastArtifact schema,
``docs/research/rcs-14/forecast-artifact-schema.json``): position, position_size,
order, order_type, side_for_execution, entry_price_for_order, stop_loss,
take_profit, leverage, capital_allocation, venue_routing, trade_intent,
promotion_to_candidate, promotion_to_production.

Fingerprint rule (Human Decision D-JEV-10 = APPROVE-PROPOSAL, 2026-09-25):

    request_fingerprint  = definition A = sha256(canonical(request))
        canonicalizer: sigforge.layer2_forecast.forecast_artifact.canonical
    response_fingerprint = definition B = sha256(verbatim response bytes)
        canonicalizer: none (raw bytes; re-serializing the parsed body is FORBIDDEN)
    decision_fingerprint = definition C = sha256(canonical_serialization.fingerprint(payload))
        canonicalizer: sigforge.contracts.canonical_serialization.fingerprint

No implicit canonicalization: every fingerprint field ships with its definition
string, its canonicalizer id and the fingerprint-rule schema version, and the
model fails closed if any of them is altered.

Layer discipline: this module lives in the ``contracts`` plane and therefore must
not import any ``layer*`` module (``governance/checks/architecture_boundary``),
so the request-side canonicalizer is referenced by ID (and verified by the
contract tests against the frozen implementation) instead of being imported.

Temporal semantics (Human Decision D-JEV-07 = T2, 2026-09-25):

    as_of = the LAST input bar's label (= input_window.end); it is NOT an
    availability boundary.  ``data_availability_timestamp`` = when that last
    input row became available.  Enforced here:
        as_of <= data_availability_timestamp <= created_at_utc
    (PT chain T_exchange <= T_available <= T_forecast_created <= T_entry; the
    entry boundary T_entry is deliberately NOT represented — no entry/decision
    time exists in the research plane, so it cannot be asserted).
    This module performs NO runtime temporal enforcement on the forecast layer.

Immutable storage compatibility (Human Decision D-JEV-11 = APPROVE-PROPOSAL):
an observation lives at ``<root>/<request_fingerprint>/<response_fingerprint>.json``
with exclusive-create semantics; ``response_ref`` must END with that
identity-derived relative path.  This module never writes, moves or deletes.
"""

from __future__ import annotations

import hashlib
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
    fingerprint as canonical_fingerprint,
    is_hex64,
)

DECISION_ARTIFACT_KIND = "canonical_decision_artifact"
DECISION_ARTIFACT_SCHEMA_VERSION = "decision-artifact-v1"
FINGERPRINT_RULE_SCHEMA_VERSION = "jev-fingerprint-rule-v1"
FINGERPRINT_TARGET = "decision_artifact_v1"

REQUEST_FINGERPRINT_DEFINITION = "A: sha256(canonical(request))"
REQUEST_FINGERPRINT_CANONICALIZER_ID = (
    "sigforge.layer2_forecast.forecast_artifact.canonical"
)
RESPONSE_FINGERPRINT_DEFINITION = "B: sha256(verbatim response bytes)"
RESPONSE_FINGERPRINT_CANONICALIZER_ID = "verbatim-bytes"
DECISION_FINGERPRINT_DEFINITION = (
    "C: sha256(canonical_serialization.fingerprint(payload))"
)
DECISION_FINGERPRINT_CANONICALIZER_ID = (
    "sigforge.contracts.canonical_serialization.fingerprint"
)

#: storage identity rule (D-JEV-11); ``response_ref`` must end with this suffix.
OBSERVATION_RELATIVE_PATH_SUFFIX = (
    "{request_fingerprint}/{response_fingerprint}.json"
)

#: inherited verbatim from the frozen ForecastArtifact schema (see module docstring)
FORBIDDEN_FIELDS = frozenset(
    {
        "position",
        "position_size",
        "order",
        "order_type",
        "side_for_execution",
        "entry_price_for_order",
        "stop_loss",
        "take_profit",
        "leverage",
        "capital_allocation",
        "venue_routing",
        "trade_intent",
        "promotion_to_candidate",
        "promotion_to_production",
    }
)

#: fields covered by the self-excluding decision fingerprint
FINGERPRINT_PAYLOAD_FIELDS = (
    "kind",
    "schema_version",
    "fingerprint_rule_schema_version",
    "decision_id",
    "forecast_fingerprint",
    "state_fingerprint",
    "question_schema_fingerprint",
    "question_schema_version",
    "as_of",
    "data_availability_timestamp",
    "provider",
    "provider_endpoint",
    "requested_model",
    "resolved_model",
    "request_fingerprint",
    "response_fingerprint",
    "created_at_utc",
)

_HEX64_FIELDS = (
    "forecast_fingerprint",
    "state_fingerprint",
    "question_schema_fingerprint",
    "request_fingerprint",
    "response_fingerprint",
)


def response_fingerprint(raw_response: bytes) -> str:
    """Definition B: sha256 over the VERBATIM response bytes (never a re-encoding)."""
    if not isinstance(raw_response, (bytes, bytearray, memoryview)) or not raw_response:
        raise ValueError(
            "RESPONSE_BYTES_REQUIRED: definition B hashes the verbatim response "
            "bytes; if the raw bytes are unavailable no B fingerprint can be claimed"
        )
    return hashlib.sha256(bytes(raw_response)).hexdigest()


def decision_fingerprint(payload: dict[str, Any]) -> str:
    """Definition C: sha256 over the canonical serialization of ``payload``."""
    return canonical_fingerprint(payload)


def observation_relative_path(
    request_fingerprint: str, response_fingerprint: str
) -> str:
    """D-JEV-11 storage identity (relative to the observation root)."""
    return OBSERVATION_RELATIVE_PATH_SUFFIX.format(
        request_fingerprint=request_fingerprint,
        response_fingerprint=response_fingerprint,
    )


class DecisionArtifactV1(BaseModel):
    """Immutable envelope of one model observation (contract surface only)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str = DECISION_ARTIFACT_KIND
    schema_version: str = DECISION_ARTIFACT_SCHEMA_VERSION
    fingerprint_rule_schema_version: str = FINGERPRINT_RULE_SCHEMA_VERSION

    decision_id: str
    created_at_utc: str

    forecast_fingerprint: str
    state_fingerprint: str
    question_schema_fingerprint: str
    question_schema_version: str

    as_of: str
    data_availability_timestamp: str

    provider: str
    provider_endpoint: str
    requested_model: str
    resolved_model: str

    request_fingerprint: str
    request_fingerprint_definition: str = REQUEST_FINGERPRINT_DEFINITION
    request_canonicalizer_id: str = REQUEST_FINGERPRINT_CANONICALIZER_ID
    response_fingerprint: str
    response_fingerprint_definition: str = RESPONSE_FINGERPRINT_DEFINITION
    response_canonicalizer_id: str = RESPONSE_FINGERPRINT_CANONICALIZER_ID
    decision_fingerprint: str = ""
    decision_fingerprint_definition: str = DECISION_FINGERPRINT_DEFINITION
    decision_canonicalizer_id: str = DECISION_FINGERPRINT_CANONICALIZER_ID

    response_ref: str

    @field_validator(
        "decision_id",
        "question_schema_version",
        "provider",
        "provider_endpoint",
        "requested_model",
        "resolved_model",
        "response_ref",
        mode="before",
    )
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="decision_artifact")

    @field_validator(*_HEX64_FIELDS, mode="before")
    @classmethod
    def _hex64(cls, value: Any) -> str:
        text = str(value or "")
        if not is_hex64(text):
            raise ValueError("DECISION_ARTIFACT_FINGERPRINTS_MUST_BE_HEX64")
        return text

    @field_validator("decision_fingerprint", mode="before")
    @classmethod
    def _decision_hex64_or_empty(cls, value: Any) -> str:
        text = str(value or "")
        if text and not is_hex64(text):
            raise ValueError("DECISION_FINGERPRINT_MUST_BE_HEX64")
        return text

    @field_validator("created_at_utc", "as_of", "data_availability_timestamp", mode="before")
    @classmethod
    def _timestamp(cls, value: Any) -> str:
        return coerce(canonical_timestamp, value, field="decision_artifact")

    @field_validator("kind")
    @classmethod
    def _kind(cls, value: str) -> str:
        if value != DECISION_ARTIFACT_KIND:
            raise ValueError("DECISION_ARTIFACT_KIND_MISMATCH")
        return value

    @field_validator("schema_version")
    @classmethod
    def _schema_version(cls, value: str) -> str:
        if value != DECISION_ARTIFACT_SCHEMA_VERSION:
            raise ValueError("DECISION_ARTIFACT_SCHEMA_VERSION_MISMATCH")
        return value

    @field_validator("fingerprint_rule_schema_version")
    @classmethod
    def _rule_version(cls, value: str) -> str:
        if value != FINGERPRINT_RULE_SCHEMA_VERSION:
            raise ValueError("FINGERPRINT_RULE_SCHEMA_VERSION_MISMATCH")
        return value

    @field_validator(
        "request_fingerprint_definition",
        "request_canonicalizer_id",
        "response_fingerprint_definition",
        "response_canonicalizer_id",
        "decision_fingerprint_definition",
        "decision_canonicalizer_id",
    )
    @classmethod
    def _declared_rule(cls, value: str, info: Any) -> str:
        expected = {
            "request_fingerprint_definition": REQUEST_FINGERPRINT_DEFINITION,
            "request_canonicalizer_id": REQUEST_FINGERPRINT_CANONICALIZER_ID,
            "response_fingerprint_definition": RESPONSE_FINGERPRINT_DEFINITION,
            "response_canonicalizer_id": RESPONSE_FINGERPRINT_CANONICALIZER_ID,
            "decision_fingerprint_definition": DECISION_FINGERPRINT_DEFINITION,
            "decision_canonicalizer_id": DECISION_FINGERPRINT_CANONICALIZER_ID,
        }[info.field_name]
        if value != expected:
            raise ValueError(f"FINGERPRINT_RULE_DECLARATION_MISMATCH:{info.field_name}")
        return value

    @model_validator(mode="before")
    @classmethod
    def _reject_forbidden_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            bad = sorted(FORBIDDEN_FIELDS & set(data))
            if bad:
                raise ValueError(f"DECISION_ARTIFACT_FORBIDDEN_FIELDS:{bad}")
        return data

    @model_validator(mode="after")
    def _bind_decision_fingerprint(self) -> "DecisionArtifactV1":
        computed = decision_fingerprint(self.fingerprint_payload())
        if not self.decision_fingerprint:
            object.__setattr__(self, "decision_fingerprint", computed)
        elif self.decision_fingerprint != computed:
            raise ValueError("DECISION_FINGERPRINT_MISMATCH")
        return self

    @model_validator(mode="after")
    def _temporal_representation(self) -> "DecisionArtifactV1":
        # D-JEV-07 = T2: as_of is the input window end label; availability may
        # follow it, but never precede it, and the artifact is created afterwards.
        if self.data_availability_timestamp < self.as_of:
            raise ValueError("TEMPORAL_AVAILABILITY_BEFORE_AS_OF_LABEL")
        if self.created_at_utc < self.data_availability_timestamp:
            raise ValueError("TEMPORAL_CREATED_BEFORE_AVAILABILITY")
        return self

    @model_validator(mode="after")
    def _storage_identity(self) -> "DecisionArtifactV1":
        suffix = observation_relative_path(
            self.request_fingerprint, self.response_fingerprint
        )
        if not self.response_ref.endswith(suffix):
            raise ValueError("RESPONSE_REF_NOT_DERIVED_FROM_OBSERVATION_IDENTITY")
        return self

    def fingerprint_payload(self) -> dict[str, Any]:
        """Self-excluding canonical payload covered by ``decision_fingerprint``."""
        return {name: getattr(self, name) for name in FINGERPRINT_PAYLOAD_FIELDS}
