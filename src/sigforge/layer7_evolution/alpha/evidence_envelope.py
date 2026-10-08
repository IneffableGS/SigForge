from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaEvidence:
    """System-owned validated evidence envelope."""

    alpha_ref: str
    hypothesis_id: str
    edge_bps: float
    gross_edge_bps: float
    tca_bps: float
    net_edge_bps: float
    ci_low: float
    ci_high: float
    sample_count: int
    certified: bool
    derivation: str
    provenance: dict[str, Any]
    evidence_fingerprints: dict[str, str]
    validated_at: str
    # DEC-CERTAUTH-2026-09-16: evidence-level gate result. NOT a certification
    # authority signal; ``certified`` is retained temporarily as a deprecated
    # alias of this value until the de-authorization migration completes.
    evidence_gate_passed: bool = False
    # HG-04 (Human Gate, APPROVED): declared economic-evidence type carried by
    # the evidence envelope. Type identity only -- it never feeds the edge
    # arithmetic, and an empty value must fail closed at Certification.
    evidence_type: str = ""
    gross_ci_low_bps: float | None = None
    gross_ci_high_bps: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "hypothesis_id": self.hypothesis_id,
            "edge_bps": self.edge_bps,
            "gross_edge_bps": self.gross_edge_bps,
            "tca_bps": self.tca_bps,
            "net_edge_bps": self.net_edge_bps,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "gross_ci_low_bps": self.gross_ci_low_bps,
            "gross_ci_high_bps": self.gross_ci_high_bps,
            "sample_count": self.sample_count,
            "certified": self.certified,
            "derivation": self.derivation,
            "provenance": dict(self.provenance),
            "evidence_fingerprints": dict(self.evidence_fingerprints),
            "validated_at": self.validated_at,
            "evidence_type": self.evidence_type,
        }
