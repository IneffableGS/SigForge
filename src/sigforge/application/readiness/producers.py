"""Readiness fact producers for the application/coordinator layer.

Each function consumes an already-authoritative canonical object.  The
assembler never infers readiness from module existence, configuration, or
historical reports.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.canonical_expected_economics import (
    CanonicalEconomicsError,
    produce_expected_economics,
)
from sigforge.application.certification_provenance import (
    verify_certification_provenance,
)
from sigforge.application.dataset_manifest import verify_dataset_identity
from sigforge.application.readiness.assembler import SmallLiveReadinessFacts
from sigforge.application.research_certification import DEFAULT_MIN_SAMPLES
from sigforge.contracts.dataset_identity import DatasetIdentity
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_EDGE_BUFFER_BPS,
)


@dataclass(frozen=True)
class ResearchPlaneReadinessInputs:
    """Canonical research-plane inputs for readiness assembly.

    All objects are optional.  Missing objects stay fail-closed; the function
    never substitutes a different subsystem's authority for the missing one.
    """

    candidate: Any | None = None
    certification_decision_store: Any | None = None
    evidence: Any | None = None
    qualification: QualificationResult | None = None
    dataset_identity: DatasetIdentity | None = None
    dataset_root: Path | str | None = None


def build_small_live_readiness_facts_from_research_plane(
    inputs: ResearchPlaneReadinessInputs,
) -> SmallLiveReadinessFacts:
    """Map existing research-plane authorities onto the readiness contract.

    Fields with no authoritative producer remain ``None`` and therefore remain
    explicit blockers in the canonical boolean readiness state.
    """

    facts = SmallLiveReadinessFacts()

    if inputs.candidate is not None:
        try:
            provenance = verify_certification_provenance(
                inputs.candidate,
                inputs.certification_decision_store,
            )
        except Exception:
            provenance = None
        if provenance is not None:
            facts = replace(
                facts,
                certification_evidence_verified=provenance.ok,
                certified_candidate=provenance.ok,
            )

    if inputs.evidence is not None:
        try:
            economics = produce_expected_economics(inputs.evidence)
        except CanonicalEconomicsError:
            economics = None
        if economics is not None:
            facts = replace(
                facts,
                positive_net_economics_verified=(
                    economics.expected_net_edge_bps > Decimal("0")
                ),
                # per-trade edge gate (CHG-2026-11-012): expected net edge >= 22 - 17 = 5 bps
                edge_buffer_verified=(
                    economics.expected_net_edge_bps
                    >= Decimal(str(PRODUCTION_EDGE_BUFFER_BPS))
                ),
                sample_count_ok=int(inputs.evidence.sample_count) >= int(
                    DEFAULT_MIN_SAMPLES
                ),
            )

    if inputs.qualification is not None:
        facts = replace(
            facts,
            multiplicity_accounted=(
                inputs.qualification.criterion_results.get("multiplicity") == "PASS"
            ),
        )

    if inputs.dataset_identity is not None:
        dataset_ok, _reasons = verify_dataset_identity(
            inputs.dataset_identity,
            root=inputs.dataset_root,
        )
        facts = replace(
            facts,
            immutable_dataset_verified=dataset_ok,
        )

    return facts


__all__ = [
    "ResearchPlaneReadinessInputs",
    "build_small_live_readiness_facts_from_research_plane",
]
