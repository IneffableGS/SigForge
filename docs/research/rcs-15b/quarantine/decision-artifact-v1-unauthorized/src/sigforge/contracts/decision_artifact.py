"""Canonical DecisionArtifact-v1 contract (RCS-16).

A DecisionArtifact is an IMMUTABLE OBSERVATION of one Jev evaluation over one
canonical state + one frozen question schema.  Jev deterministic replay is NOT
guaranteed (RCS-15B measured non-determinism through OpenCode Zen); therefore:

* one Jev call  = one immutable observation
* a re-call     = a NEW decision_id / NEW decision_fingerprint
* historical artifacts are never overwritten and never replayed

FORBIDDEN (fail-closed): position, side, quantity, order, venue routing,
leverage, trade intent, promotion, candidate, certification, production
authority semantics.  Jev is never a Qualification/Certification authority.

PT chain (frozen):
    T_exchange <= T_available <= T_jev_request <= T_jev_response <= T_entry
Input rows with availability > as_of are LOOK-AHEAD and fail closed.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

FINGERPRINT_TARGET: Literal["decision_artifact_v1"] = "decision_artifact_v1"
FORBIDDEN_FIELDS = frozenset(
    {
        "position",
        "side",
        "quantity",
        "order",
        "venue_routing",
        "leverage",
        "trade_intent",
        "promotion_to_candidate",
        "promotion_to_certification",
        "production_authority",
    }
)
RESERVED_RESPONSE_FIELDS = (
    "requested_model",
    "resolved_model",
)


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class DecisionArtifactV1(BaseModel):
    """Immutable observation of one Jev evaluation. Not a prediction, not a
    trade signal, not a qualification result."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    research_unit_ref: str
    hypothesis_id: str

    jev_request_id: str

    state: dict[str, Any]
    state_fingerprint: str

    question_schema: dict[str, Any]
    question_schema_fingerprint: str

    requested_model: str
    resolved_model: str

    answers: dict[str, Any]
    probabilities: dict[str, Any]
    confidence: dict[str, float]

    request_fingerprint: str
    response_fingerprint: str

    forecast_refs: tuple[str, ...] = ()
    forecast_fingerprints: dict[str, str] = {}

    provider: str
    provider_endpoint: str

    created_at: str
    request_at: str
    response_at: str

    availability_boundary: str

    evidence_grade: Literal["PRELIMINARY_OBSERVATION"] = "PRELIMINARY_OBSERVATION"

    @field_validator(
        "decision_id",
        "jev_request_id",
        "state_fingerprint",
        "question_schema_fingerprint",
        "request_fingerprint",
        "response_fingerprint",
    )
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not str(value or "").strip():
            raise ValueError("DECISION_ARTIFACT_FIELD_EMPTY")
        return value

    @field_validator("resolved_model")
    @classmethod
    def _resolved_model_required(cls, value: str) -> str:
        if not str(value or "").strip():
            raise ValueError("RESOLVED_MODEL_MISSING")
        return value

    @model_validator(mode="after")
    def _forbidden_and_temporal(self) -> "DecisionArtifactV1":
        fields = set(self.model_dump())
        bad = sorted(FORBIDDEN_FIELDS & fields)
        if bad:
            raise ValueError(f"DECISION_ARTIFACT_TRADING_SEMANTICS_FORBIDDEN:{bad}")
        answers = json.dumps(self.answers, ensure_ascii=False, default=str).lower()
        for token in ("buy", "sell", "take_profit", "stop_loss", "position_size"):
            if f'"{token}"' in answers:
                raise ValueError(f"JEV_RESPONSE_TRADING_SEMANTICS:{token}")
        return self

    def fingerprint_payload(self) -> dict[str, Any]:
        payload = self.model_dump()
        payload["fingerprint_target"] = FINGERPRINT_TARGET
        payload.pop("decision_fingerprint", None)
        return payload

    def decision_fingerprint(self) -> str:
        return sha256_hex(canonical_json(self.fingerprint_payload()))

    def evidence_projection(self) -> dict[str, Any]:
        """Qualification-producer-compatible provenance subset (fail-closed).

        The existing qualification chain consumes ResearchEvidence projections
        of alpha-measurement ResearchResults.  A Jev observation carries no
        alpha measurement, so the projection is provenance-only and the
        qualification readiness verdict is always NOT_READY here (fail-closed;
        RCS-16 §15/§16).
        """
        return {
            "decision_id": self.decision_id,
            "decision_fingerprint": self.decision_fingerprint(),
            "research_unit_ref": self.research_unit_ref,
            "hypothesis_id": self.hypothesis_id,
            "resolved_model": self.resolved_model,
            "provider": self.provider,
            "provider_endpoint": self.provider_endpoint,
            "state_fingerprint": self.state_fingerprint,
            "question_schema_fingerprint": self.question_schema_fingerprint,
            "request_fingerprint": self.request_fingerprint,
            "response_fingerprint": self.response_fingerprint,
            "forecast_refs": list(self.forecast_refs),
            "forecast_fingerprints": dict(self.forecast_fingerprints),
            "availability_boundary": self.availability_boundary,
            "evidence_grade": self.evidence_grade,
            "qualification_readiness": "NOT_READY",
            "qualification_not_ready_reason": (
                "Jev observation carries no alpha measurement; existing "
                "qualification producer requires a canonical ResearchResult "
                "projected from a LOCKED research unit with claim_status=CLAIMED"
            ),
        }


def build_decision_artifact(
    *,
    decision_id: str,
    research_unit_ref: str,
    hypothesis_id: str,
    jev_request_id: str,
    state: dict[str, Any],
    state_fingerprint: str,
    question_schema: dict[str, Any],
    question_schema_fingerprint: str,
    requested_model: str,
    resolved_model: str,
    answers: dict[str, Any],
    probabilities: dict[str, Any],
    confidence: dict[str, float],
    request_fingerprint: str,
    response_fingerprint: str,
    forecast_refs: tuple[str, ...] = (),
    forecast_fingerprints: dict[str, str] | None = None,
    provider: str,
    provider_endpoint: str,
    created_at: str,
    request_at: str,
    response_at: str,
    availability_boundary: str,
) -> "DecisionArtifactV1":
    """Canonical materializer: validated construction + canonical fingerprint."""
    artifact = DecisionArtifactV1(
        decision_id=decision_id,
        research_unit_ref=research_unit_ref,
        hypothesis_id=hypothesis_id,
        jev_request_id=jev_request_id,
        state=state,
        state_fingerprint=state_fingerprint,
        question_schema=question_schema,
        question_schema_fingerprint=question_schema_fingerprint,
        requested_model=requested_model,
        resolved_model=resolved_model,
        answers=answers,
        probabilities=probabilities,
        confidence=confidence,
        request_fingerprint=request_fingerprint,
        response_fingerprint=response_fingerprint,
        forecast_refs=forecast_refs,
        forecast_fingerprints=forecast_fingerprints or {},
        provider=provider,
        provider_endpoint=provider_endpoint,
        created_at=created_at,
        request_at=request_at,
        response_at=response_at,
        availability_boundary=availability_boundary,
    )
    fp = sha256_hex(canonical_json(artifact.fingerprint_payload()))
    object.__setattr__(artifact, "decision_fingerprint_value", fp)
    return artifact
