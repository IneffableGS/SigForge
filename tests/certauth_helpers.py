"""Shared helpers for certification authority consolidation tests (K-series).

These helpers produce REAL canonical CertificationDecision artifacts (via the
unique authority) and candidates whose provenance is verifiable. They are test
fixtures and must never be used as production evidence.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from sigforge.application.decision_store import DecisionStore
from sigforge.application.research_certification import evaluate_certification
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)


def hex64(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def valid_authority_package(
    *,
    evidence_fingerprint: str | None = None,
    candidate_id: str = "cand-1",
    research_run_id: str = "run-1",
    hypothesis_id: str = "H-TEST",
    qualification_result_ref: str = "qual-ref-1",
    sample_count: int = 100,
    net_ci_low_bps: float = 25.0,
    net_edge_bps: float = 40.0,
) -> dict[str, Any]:
    """A package that satisfies the authority's frozen statistical gates."""
    return {
        "evidence_fingerprint": evidence_fingerprint or hex64("evidence"),
        "candidate_id": candidate_id,
        "research_run_id": research_run_id,
        "hypothesis_id": hypothesis_id,
        "qualification_result_ref": qualification_result_ref,
        "criteria": {
            name: "PASS"
            for name in (
                "oos",
                "robustness",
                "replication",
                "multiplicity",
                "evidence_integrity",
                "provenance_integrity",
            )
        },
        "numbers": {
            "net_ci_low_bps": net_ci_low_bps,
            "net_edge_bps": net_edge_bps,
            "sample_count": sample_count,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }


def seed_decision(
    store_root: Path | str,
    *,
    evidence_fingerprint: str | None = None,
    candidate_id: str = "cand-1",
    evidence_type_verified: str | None = DIRECTIONAL_TRADE_EDGE,
    **package_overrides: Any,
) -> tuple[CertificationDecision, DecisionStore]:
    """Evaluate + persist a canonical decision into a tmp DecisionStore.

    HG-04: the authority now requires an already-verified economic evidence
    type. This fixture models the *verified* DIRECTIONAL_TRADE_EDGE flow; pass
    ``evidence_type_verified=None`` to exercise the fail-closed default.
    """
    decision = evaluate_certification(
        valid_authority_package(
            evidence_fingerprint=evidence_fingerprint,
            candidate_id=candidate_id,
            **package_overrides,
        ),
        evidence_type_verified=evidence_type_verified,
    )
    root = Path(store_root)
    store = DecisionStore([root])
    store.write(decision, root / "certification_decision.json")
    return decision, store


def verified_candidate(
    decision: CertificationDecision,
    *,
    symbol: str = "BTC/USDT",
    evidence_fingerprint: str | None = None,
    **overrides: Any,
) -> FirstOrderCandidate:
    """A candidate whose provenance matches the seeded decision exactly."""
    base: dict[str, Any] = dict(
        symbol=symbol,
        horizon=6,
        direction="long",
        # GAP-B: default bindings match the decision's identity exactly.
        candidate_id=decision.candidate_id,
        strategy_id=decision.hypothesis_id,
        model_id="m1",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
        certified=True,
        evidence_fingerprint=(
            evidence_fingerprint
            if evidence_fingerprint is not None
            else decision.evidence_fingerprint
        ),
        certification_decision_ref=decision.decision_id,
        certification_decision_fingerprint=decision.decision_fingerprint,
        evidence_gate_passed=True,
    )
    base.update(overrides)
    return FirstOrderCandidate(**base)


def seed_registry(
    decision: CertificationDecision,
    *,
    path,
    strategy_version: str = "m1",
):
    """Seed a durable, ACTIVE production-registry record for a fixture decision.

    Ephemeral test fixture only: it must never be written into production
    persistence (tmp_path scopes the JSON store).
    """
    from datetime import datetime, timedelta, timezone

    from sigforge.application.production_strategy_registry import (
        ProductionStrategyRecord,
        ProductionStrategyRegistry,
    )

    now = datetime.now(timezone.utc)
    registry = ProductionStrategyRegistry(path)
    registry.upsert(
        ProductionStrategyRecord(
            strategy_id=decision.hypothesis_id,
            strategy_version=strategy_version,
            candidate_id=decision.candidate_id,
            certification_decision_ref=decision.decision_id,
            certification_decision_fingerprint=decision.decision_fingerprint,
            evidence_fingerprint=decision.evidence_fingerprint,
            effective_from=(now - timedelta(hours=1)).isoformat(),
            expires_at=(now + timedelta(days=365)).isoformat(),
        )
    )
    return registry
