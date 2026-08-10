"""Sprint 8: canonical evidence envelope for promotion binding (additive).

Every promotion-required evidence artifact can be wrapped in an
``EvidenceEnvelope`` that binds it to (model_id, manifest_fingerprint,
evidence_name, stage, scope). The envelope fingerprint is deterministic over
the binding fields + data and intentionally EXCLUDES ``produced_at`` so
identical evidence always fingerprints identically.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

SCOPE_MODEL = "model"
SCOPE_SYSTEM = "system"
VALID_SCOPES = frozenset({SCOPE_MODEL, SCOPE_SYSTEM})


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def fingerprint_envelope(payload: dict[str, Any]) -> str:
    """Deterministic SHA-256 over binding fields + data (produced_at excluded)."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EvidenceEnvelope:
    model_id: str
    manifest_fingerprint: str
    evidence_name: str
    stage: str
    scope: str
    produced_at: str
    data: dict[str, Any] = field(default_factory=dict)
    research_only: bool = False
    envelope_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.evidence_name:
            raise ValueError("evidence_name is required")
        if not self.stage:
            raise ValueError("stage is required")
        if self.scope not in VALID_SCOPES:
            raise ValueError(f"invalid scope: {self.scope!r}")
        if self.scope == SCOPE_MODEL and not self.model_id:
            raise ValueError("model scope requires model_id")
        if self.scope == SCOPE_MODEL and not self.manifest_fingerprint:
            raise ValueError("model scope requires manifest_fingerprint")
        if not self.envelope_fingerprint:
            object.__setattr__(
                self,
                "envelope_fingerprint",
                fingerprint_envelope(self._payload()),
            )

    def _payload(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "manifest_fingerprint": self.manifest_fingerprint,
            "evidence_name": self.evidence_name,
            "stage": self.stage,
            "scope": self.scope,
            "research_only": bool(self.research_only),
            "data": dict(self.data),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self._payload(),
            "produced_at": self.produced_at,
            "envelope_fingerprint": self.envelope_fingerprint,
        }

    def verify_fingerprint(self) -> bool:
        return self.envelope_fingerprint == fingerprint_envelope(self._payload())


def make_envelope(
    *,
    model_id: str = "",
    manifest_fingerprint: str = "",
    evidence_name: str,
    stage: str,
    scope: str = SCOPE_MODEL,
    data: dict[str, Any] | None = None,
    research_only: bool = False,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """Build an envelope (additive helper; never mutates source objects)."""
    return EvidenceEnvelope(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        evidence_name=evidence_name,
        stage=stage,
        scope=scope,
        produced_at=produced_at or datetime.now(timezone.utc).isoformat(),
        data=dict(data or {}),
        research_only=bool(research_only),
    )


def parse_envelope(text: str) -> EvidenceEnvelope:
    """Parse + verify an envelope from JSON text (fail-closed)."""
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("envelope must be a JSON object")
    required = (
        "model_id",
        "manifest_fingerprint",
        "evidence_name",
        "stage",
        "scope",
        "produced_at",
    )
    for key in required:
        if key not in payload:
            raise ValueError(f"missing envelope field: {key}")
    envelope = EvidenceEnvelope(
        model_id=str(payload["model_id"]),
        manifest_fingerprint=str(payload["manifest_fingerprint"]),
        evidence_name=str(payload["evidence_name"]),
        stage=str(payload["stage"]),
        scope=str(payload["scope"]),
        produced_at=str(payload["produced_at"]),
        data=dict(payload.get("data") or {}),
        research_only=bool(payload.get("research_only", False)),
        envelope_fingerprint=str(payload.get("envelope_fingerprint", "")),
    )
    if not envelope.verify_fingerprint():
        raise ValueError("envelope fingerprint mismatch")
    return envelope
