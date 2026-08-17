"""Wave K Phase 5 - Production Alpha Decision Authority Readiness Gate.

Read-only assessment with four distinct levels:
  TECHNICALLY_READY           - code seam complete + tested + zero default change
  EVIDENCE_READY              - a REAL, validated, auditable expected_edge_bps
  OPERATIONALLY_READY         - evidence + human approval + explicit enhance
  PRODUCTION_ENABLEMENT_READY - all of the above (never auto-enabled)

Fail-closed: ``expected_edge_bps=None`` or test-fixture provenance is NEVER
certified as production edge; IC / confidence / factor score / win rate are
never used as proxies. Missing human approval stays PENDING_APPROVAL.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS


def _valid_edge(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value)) and float(value) > 0.0


@dataclass(frozen=True)
class AuthorityReadinessReport:
    technically_ready: bool
    evidence_ready: bool
    operationally_ready: bool
    production_enablement_ready: bool
    edge_bps: float | None
    edge_provenance: str
    integration_mode: str
    human_approved: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "technically_ready": self.technically_ready,
            "evidence_ready": self.evidence_ready,
            "operationally_ready": self.operationally_ready,
            "production_enablement_ready": self.production_enablement_ready,
            "edge_bps": self.edge_bps,
            "edge_provenance": self.edge_provenance,
            "integration_mode": self.integration_mode,
            "human_approved": self.human_approved,
            "reasons": list(self.reasons),
        }


def evaluate_authority_readiness(
    *,
    state_machine_complete: bool = False,
    resolver_gating_ok: bool = False,
    gate_consumer_ok: bool = False,
    audit_binding_ok: bool = False,
    comparison_ok: bool = False,
    fail_closed_ok: bool = False,
    default_path_zero_change: bool = False,
    frozen_zone_zero_diff: bool = False,
    canonical_hygiene_ok: bool = False,
    expected_edge_bps: float | None = None,
    edge_provenance: str = "none",
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
    human_approved: bool = False,
    integration_mode: str = "audit_only",
) -> AuthorityReadinessReport:
    """Pure readiness verdict. Never writes; never auto-enables anything."""
    reasons: list[str] = []

    code_ok = all(
        (
            state_machine_complete,
            resolver_gating_ok,
            gate_consumer_ok,
            audit_binding_ok,
            comparison_ok,
            fail_closed_ok,
            default_path_zero_change,
            frozen_zone_zero_diff,
            canonical_hygiene_ok,
        )
    )
    if not code_ok:
        reasons.append("code-level readiness incomplete (see individual flags)")

    edge_valid = _valid_edge(expected_edge_bps)
    edge_ge_min = edge_valid and float(expected_edge_bps) >= min_edge_bps
    if not edge_valid:
        reasons.append(
            "expected_edge_bps missing or invalid (fail-closed; never derived "
            "from IC/confidence/factor score/win rate)"
        )
    elif not edge_ge_min:
        reasons.append(
            f"expected_edge_bps {float(expected_edge_bps):.2f} below "
            f"min_edge_bps {min_edge_bps:.2f}"
        )

    real_edge = False
    if edge_ge_min:
        if edge_provenance == "real_validated":
            real_edge = True
        elif edge_provenance == "test_fixture":
            reasons.append(
                "edge provenance test_fixture: test evidence, NOT production edge"
            )
        else:
            reasons.append(
                f"edge provenance '{edge_provenance}' not verifiable as "
                "real validated edge"
            )

    if not human_approved:
        reasons.append(
            "human approval missing (pending approval; never auto-approved)"
        )
    if integration_mode != "enhance":
        reasons.append(
            f"integration_mode {integration_mode}: enhance not enabled"
        )

    technically = code_ok
    evidence = technically and real_edge
    operational = evidence and human_approved and integration_mode == "enhance"
    production = operational
    if not production:
        reasons.append("PRODUCTION ENABLEMENT BLOCKED (see reasons above)")

    return AuthorityReadinessReport(
        technically_ready=technically,
        evidence_ready=evidence,
        operationally_ready=operational,
        production_enablement_ready=production,
        edge_bps=float(expected_edge_bps) if edge_valid else None,
        edge_provenance=edge_provenance,
        integration_mode=integration_mode,
        human_approved=human_approved,
        reasons=tuple(reasons),
    )
