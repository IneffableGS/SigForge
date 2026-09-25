"""P2 offline observation builder — immutable observation -> DecisionArtifact-v1.

Human Decisions in force (2026-09-25):

    D-JEV-07 = T2 · D-JEV-08 = QUARANTINE · D-JEV-09-P1 = COMPLETE (contract frozen)
    D-JEV-09-P2 = GO (this module) · D-JEV-10 = APPROVE-PROPOSAL
    D-JEV-11 = APPROVE-PROPOSAL · D-JEV-12 = NOT AUTHORIZED

What this module is:

    already-stored immutable observation
        -> canonical DecisionArtifact-v1 envelope

What this module is NOT (and must never become):

    * it is OFFLINE and deterministic: it opens no socket, imports no HTTP client,
      accepts no live model client, no session and no response object;
    * it never re-interprets a model answer.  It records WHAT observation was made,
      from which request, against which state/question schema, under which model
      binding, at which temporal point, with which immutable response.  It answers
      none of: should we trade / should this qualify / should this become a candidate;
    * it produces no downstream artifact: no ResearchResult, no ResearchEvidence,
      no QualificationResult, no Candidate, no Certification, no authority object.

Fail-closed rules (code strings are part of the contract surface):

    OBSERVATION_CARRIES_FORBIDDEN_FIELDS      trading semantics at the envelope top level
    MODEL_BINDING_REQUIRED                    provider / endpoint / requested / resolved
    REQUEST_FINGERPRINT_BINDING_REQUIRED      request payload + request fingerprint
    RESPONSE_FINGERPRINT_BINDING_REQUIRED     response fingerprint
    RESPONSE_BYTES_REQUIRED                   definition B needs the verbatim bytes
    RESPONSE_FINGERPRINT_MISMATCH             declared value != sha256(verbatim bytes)
                                              (a definition-A / legacy value must never be
                                               silently promoted to definition B)
    REQUEST_FINGERPRINT_NOT_REPRODUCIBLE      sha256(canonical(request)) != declared value
    FORECAST_IDENTITY_REQUIRED / _MISMATCH    forecast fingerprint unsupplied / uncorroborated
    STATE_IDENTITY_REQUIRED / _MISMATCH       state fingerprint unsupplied / uncorroborated
    QUESTION_SCHEMA_IDENTITY_REQUIRED / _MISMATCH
    TEMPORAL_BINDING_REQUIRED / _MISMATCH     as_of or availability unsupplied / uncorroborated
    TEMPORAL_AS_OF_AFTER_AVAILABILITY         as_of (window end label) after the last row's
                                              availability — violates D-JEV-07 = T2
    TEMPORAL_AVAILABILITY_AFTER_CREATED       the observation was made before its own state
                                              became available (T_available <= T_created)
    OBSERVATION_TIMESTAMP_REQUIRED            no observation timestamp

Identity is never guessed: no fingerprint is derived from a filename, a timestamp, a
question text, a request payload or a historical run.  Declared identity must be
corroborated by the observation itself, and fingerprints are verified by recomputation
(read-only) rather than trusted by label.  Legacy records are never rewritten, repaired,
renamed, moved or deleted: they are either corroborated or they fail closed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from sigforge.contracts.canonical_serialization import canonical_timestamp
from sigforge.contracts.decision_artifact_v1 import (
    FORBIDDEN_FIELDS,
    REQUEST_FINGERPRINT_CANONICALIZER_ID,
    DecisionArtifactV1,
    observation_relative_path,
)
from sigforge.layer2_forecast.forecast_artifact import canonical as canonical_json

#: D-JEV-11 observation root used by the RCS-15B recovery evidence set.
OBSERVATION_ROOT_DEFAULT = "docs/research/rcs-15b/recovery-immutable-evidence"

#: definition A canonicalizer (declared, not imported across planes).
REQUEST_CANONICALIZER_ID = REQUEST_FINGERPRINT_CANONICALIZER_ID


class ObservationError(ValueError):
    """Fail-closed builder error; the message starts with a stable code."""


class ImmutableObservationV1(BaseModel):
    """Faithful parse of a stored observation envelope (no rewriting, no promotion).

    Unknown keys are preserved (``extra="allow"``) so the stored evidence is not
    reshaped; trading semantics are rejected before the model is constructed.
    """

    model_config = ConfigDict(extra="allow", frozen=True)

    provider: str = ""
    provider_endpoint: str = ""
    requested_model: str = ""
    resolved_model: str = ""
    request: dict[str, Any] = {}
    request_fingerprint: str = ""
    response_raw: str = ""
    response_fingerprint: str = ""
    state: dict[str, Any] = {}
    state_fingerprint: str = ""
    question_schema_fingerprint: str = ""
    response_at: str = ""


def _read_envelope(raw: Any) -> ImmutableObservationV1:
    if not isinstance(raw, dict):
        raise ObservationError("OBSERVATION_NOT_AN_ENVELOPE: expected a JSON object")
    forbidden = sorted(FORBIDDEN_FIELDS & set(raw))
    if forbidden:
        raise ObservationError(f"OBSERVATION_CARRIES_FORBIDDEN_FIELDS:{forbidden}")
    return ImmutableObservationV1(**raw)


def load_observation_text(text: str) -> ImmutableObservationV1:
    """Parse a stored observation envelope from JSON text (offline, read-only)."""
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ObservationError(f"OBSERVATION_NOT_JSON:{exc}") from exc
    return _read_envelope(raw)


def load_observation(path: str | Path) -> ImmutableObservationV1:
    """Load an already-stored immutable observation (file read only)."""
    return load_observation_text(Path(path).read_text(encoding="utf-8"))


def _require(value: str, code: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ObservationError(code)
    return text


def _require_match(declared: str, observed: str, code: str, field: str) -> str:
    if not declared.strip():
        raise ObservationError(f"{code}_REQUIRED:{field}")
    if declared.strip().lower() != observed.strip().lower():
        raise ObservationError(
            f"{code}_MISMATCH:{field} declared={declared.strip()[:16]} "
            f"observed={observed.strip()[:16]}"
        )
    return declared.strip().lower()


def build_decision_artifact(
    observation: ImmutableObservationV1 | dict[str, Any],
    *,
    forecast_fingerprint: str,
    state_fingerprint: str,
    question_schema_fingerprint: str,
    question_schema_version: str,
    as_of: str,
    data_availability_timestamp: str,
    observation_root: str = OBSERVATION_ROOT_DEFAULT,
    decision_id: str = "",
) -> DecisionArtifactV1:
    """Materialize one DecisionArtifact-v1 from one stored immutable observation.

    Declared identity (forecast / state / question schema / temporal) is supplied
    explicitly by the caller and must be corroborated by the observation; nothing is
    inferred.  The same observation always yields the same artifact identity.
    """
    if isinstance(observation, dict):
        observation = _read_envelope(observation)

    # --- model binding -------------------------------------------------------
    missing = [
        name
        for name in (
            "provider",
            "provider_endpoint",
            "requested_model",
            "resolved_model",
        )
        if not str(getattr(observation, name) or "").strip()
    ]
    if missing:
        raise ObservationError(f"MODEL_BINDING_REQUIRED:{missing}")

    # --- request identity ----------------------------------------------------
    if not observation.request or not observation.request_fingerprint.strip():
        raise ObservationError(
            "REQUEST_FINGERPRINT_BINDING_REQUIRED: request payload and "
            "request_fingerprint are both required"
        )
    request_fingerprint = observation.request_fingerprint.strip().lower()
    recomputed_request = hashlib.sha256(
        canonical_json(observation.request).encode("utf-8")
    ).hexdigest()
    if recomputed_request != request_fingerprint:
        raise ObservationError(
            "REQUEST_FINGERPRINT_NOT_REPRODUCIBLE: sha256(canonical(request)) "
            f"= {recomputed_request[:16]} but the observation declares "
            f"{request_fingerprint[:16]} (definition A, canonicalizer "
            f"{REQUEST_CANONICALIZER_ID})"
        )

    # --- response identity (definition B over the verbatim bytes) ------------
    if not observation.response_fingerprint.strip():
        raise ObservationError("RESPONSE_FINGERPRINT_BINDING_REQUIRED")
    raw_response = observation.response_raw.encode("utf-8")
    if not raw_response:
        raise ObservationError(
            "RESPONSE_BYTES_REQUIRED: definition B hashes the verbatim response "
            "bytes; without them no response fingerprint can be claimed"
        )
    response_fingerprint = hashlib.sha256(raw_response).hexdigest()
    declared_response = observation.response_fingerprint.strip().lower()
    if response_fingerprint != declared_response:
        raise ObservationError(
            "RESPONSE_FINGERPRINT_MISMATCH: sha256(verbatim response bytes) = "
            f"{response_fingerprint[:16]} but the observation declares "
            f"{declared_response[:16]} — a definition-A / legacy value is not "
            "promoted to definition B"
        )

    # --- forecast / state / question-schema identity -------------------------
    forecast_fingerprint = _require_match(
        forecast_fingerprint,
        str(observation.state.get("forecast_fingerprint", "")),
        "FORECAST_IDENTITY",
        "forecast_fingerprint",
    )
    state_fingerprint = _require_match(
        state_fingerprint,
        observation.state_fingerprint,
        "STATE_IDENTITY",
        "state_fingerprint",
    )
    question_schema_fingerprint = _require_match(
        question_schema_fingerprint,
        observation.question_schema_fingerprint,
        "QUESTION_SCHEMA_IDENTITY",
        "question_schema_fingerprint",
    )
    question_schema_version = _require(
        question_schema_version, "QUESTION_SCHEMA_IDENTITY_REQUIRED:question_schema_version"
    )

    # --- temporal identity (D-JEV-07 = T2) -----------------------------------
    declared_as_of = _require(as_of, "TEMPORAL_BINDING_REQUIRED:as_of")
    declared_availability = _require(
        data_availability_timestamp, "TEMPORAL_BINDING_REQUIRED:data_availability_timestamp"
    )
    observed_as_of = str(observation.state.get("as_of", ""))
    observed_availability = str(observation.state.get("data_availability_timestamp", ""))
    if not observed_as_of or not observed_availability:
        raise ObservationError(
            "TEMPORAL_BINDING_REQUIRED: the observation state must declare as_of and "
            "data_availability_timestamp"
        )
    if canonical_timestamp(declared_as_of) != canonical_timestamp(observed_as_of):
        raise ObservationError("TEMPORAL_BINDING_MISMATCH:as_of")
    if canonical_timestamp(declared_availability) != canonical_timestamp(
        observed_availability
    ):
        raise ObservationError("TEMPORAL_BINDING_MISMATCH:data_availability_timestamp")
    created_at_utc = _require(
        observation.response_at, "OBSERVATION_TIMESTAMP_REQUIRED:response_at"
    )
    if canonical_timestamp(declared_as_of) > canonical_timestamp(declared_availability):
        raise ObservationError(
            "TEMPORAL_AS_OF_AFTER_AVAILABILITY: as_of is the input window end label "
            "and cannot follow the last input row's availability"
        )
    if canonical_timestamp(declared_availability) > canonical_timestamp(created_at_utc):
        raise ObservationError(
            "TEMPORAL_AVAILABILITY_AFTER_CREATED: the observation was created before "
            "its own state became available (T_available <= T_created)"
        )

    # --- canonical envelope --------------------------------------------------
    root = (observation_root or OBSERVATION_ROOT_DEFAULT).rstrip("/")
    response_ref = f"{root}/{observation_relative_path(request_fingerprint, response_fingerprint)}"
    stable_id = decision_id.strip() or (
        f"jev-observation:{request_fingerprint[:16]}:{response_fingerprint[:16]}"
    )
    return DecisionArtifactV1(
        decision_id=stable_id,
        created_at_utc=created_at_utc,
        forecast_fingerprint=forecast_fingerprint,
        state_fingerprint=state_fingerprint,
        question_schema_fingerprint=question_schema_fingerprint,
        question_schema_version=question_schema_version,
        as_of=declared_as_of,
        data_availability_timestamp=declared_availability,
        provider=str(observation.provider).strip(),
        provider_endpoint=str(observation.provider_endpoint).strip(),
        requested_model=str(observation.requested_model).strip(),
        resolved_model=str(observation.resolved_model).strip(),
        request_fingerprint=request_fingerprint,
        response_fingerprint=response_fingerprint,
        response_ref=response_ref,
    )
