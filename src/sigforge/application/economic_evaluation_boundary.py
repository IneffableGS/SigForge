"""ECONOMIC EVALUATION BOUNDARY — read-only predicate (Research/Evaluation read side).

Answers exactly one question:

    "May this EconomicSample be referenced as economic fact by Evaluation read side?"

It never answers whether evaluation is done, whether a strategy passes, or
whether anything may trade. ALLOWED here grants no authority of any kind.

Frozen semantics reused (never redefined, never extended):

* ``EconomicSample`` identity + COMPLETE rules (contracts/economic_sample.py)
* provenance classes REAL_EXCHANGE_FILL / PAPER_SIMULATION /
  HISTORICAL_OOS_RECONSTRUCTED (contracts/economic_execution_event.py)
* HISTORICAL requires execution_model_ref (contract-enforced)
* Research numbers (net_edge_bps, backtest returns, hypothetical pnl) are not
  facts and can never construct-or-imply an EconomicSample through this module
  (it takes only ``EconomicSample`` instances and rejects everything else)

Hard prohibitions (AST-enforced by tests/test_economic_evaluation_boundary.py):

* no EvaluationLedger read/write, no TradeEvaluator, no Evolution*,
  no optimizer, no Certification, no OMS, no layer5_execution, no orders,
  no config writes, no new identity/provenance namespaces
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import is_hex64
from sigforge.contracts.economic_execution_event import EVENT_PROVENANCES
from sigforge.contracts.economic_sample import EconomicSample

BOUNDARY_VERSION = "economic-evaluation-boundary-v1"

REAL_FILL = "REAL_EXCHANGE_FILL"
PAPER = "PAPER_SIMULATION"
HISTORICAL = "HISTORICAL_OOS_RECONSTRUCTED"


class EvaluationReferenceStatus(StrEnum):
    ALLOWED = "ALLOWED"
    DENIED = "DENIED"


class BoundaryReason(StrEnum):
    NOT_AN_ECONOMIC_SAMPLE = "NOT_AN_ECONOMIC_SAMPLE"
    BAD_SAMPLE_IDENTITY = "BAD_SAMPLE_IDENTITY"
    MISSING_LIFECYCLE = "MISSING_LIFECYCLE"
    MISSING_ENTRY_EVENT = "MISSING_ENTRY_EVENT"
    MISSING_EXIT_EVENT = "MISSING_EXIT_EVENT"
    MIXED_PROVENANCE = "MIXED_PROVENANCE"
    UNKNOWN_PROVENANCE = "UNKNOWN_PROVENANCE"
    PAPER_IS_SIMULATION = "PAPER_IS_SIMULATION"
    HISTORICAL_IS_RECONSTRUCTION = "HISTORICAL_IS_RECONSTRUCTION"
    INCOMPLETE_LIFECYCLE = "INCOMPLETE_LIFECYCLE"
    INCOMPLETE_ECONOMICS = "INCOMPLETE_ECONOMICS"
    DEGENERATE_LEG = "DEGENERATE_LEG"
    ELIGIBLE_REAL_FILL = "ELIGIBLE_REAL_FILL"


@dataclass(frozen=True)
class EconomicEvaluationEligibility:
    """Minimal verdict: may-reference or must-reject, with machine reason."""

    status: EvaluationReferenceStatus
    reason: BoundaryReason
    economic_sample_id: str = ""
    boundary_version: str = BOUNDARY_VERSION


def _denied(reason: BoundaryReason, sample_id: str = "") -> EconomicEvaluationEligibility:
    return EconomicEvaluationEligibility(
        status=EvaluationReferenceStatus.DENIED,
        reason=reason,
        economic_sample_id=sample_id,
    )


def evaluate_economic_evaluation_boundary(
    sample: Any,
) -> EconomicEvaluationEligibility:
    """Pure, deterministic, side-effect free boundary predicate."""
    if not isinstance(sample, EconomicSample):
        # AlphaEvidence / ResearchResult / raw numbers / dicts / None all land
        # here: a number is never a fact, no matter its value.
        return _denied(BoundaryReason.NOT_AN_ECONOMIC_SAMPLE)
    try:
        sample_id = sample.economic_sample_id
    except Exception:
        return _denied(BoundaryReason.BAD_SAMPLE_IDENTITY)
    if not is_hex64(sample_id):
        return _denied(BoundaryReason.BAD_SAMPLE_IDENTITY)
    lifecycle = sample.lifecycle_identity
    if lifecycle is None or not tuple(getattr(lifecycle, "entry_components", ()) or ()):
        return _denied(BoundaryReason.MISSING_LIFECYCLE, sample_id)
    entry = sample.entry_event
    if entry is None or getattr(entry, "event_role", None) != "ENTRY":
        return _denied(BoundaryReason.MISSING_ENTRY_EVENT, sample_id)
    if sample.provenance not in EVENT_PROVENANCES:
        return _denied(BoundaryReason.UNKNOWN_PROVENANCE, sample_id)
    legs = (sample.entry_event, sample.exit_event)
    for leg in legs:
        if leg is not None and getattr(leg, "provenance", None) != sample.provenance:
            return _denied(BoundaryReason.MIXED_PROVENANCE, sample_id)
    if sample.provenance == PAPER:
        # PAPER_SIMULATION is a valid contract class but simulated economics:
        # it must never be referenced as execution truth.
        return _denied(BoundaryReason.PAPER_IS_SIMULATION, sample_id)
    if sample.provenance == HISTORICAL:
        # HISTORICAL_OOS_RECONSTRUCTED is model-dependent reconstruction
        # (research plane), not execution fact.
        return _denied(BoundaryReason.HISTORICAL_IS_RECONSTRUCTION, sample_id)
    if sample.state != "COMPLETE":
        # Non-COMPLETE states carry no settled economics (contract: they carry
        # a reason_code instead). Unsettled lifecycles are not referenceable.
        return _denied(BoundaryReason.INCOMPLETE_LIFECYCLE, sample_id)
    if sample.exit_event is None or getattr(sample.exit_event, "event_role", None) != "EXIT":
        return _denied(BoundaryReason.MISSING_EXIT_EVENT, sample_id)
    economics = sample.economics_payload()
    numeric_keys = (
        "entry_notional", "gross_pnl", "fee", "slippage",
        "funding", "net_pnl", "net_bps",
    )
    if any(economics.get(key) is None for key in numeric_keys):
        return _denied(BoundaryReason.INCOMPLETE_ECONOMICS, sample_id)
    if sample.entry_notional is None or sample.entry_notional <= 0:
        return _denied(BoundaryReason.INCOMPLETE_ECONOMICS, sample_id)
    for leg in (sample.entry_event, sample.exit_event):
        if not tuple(getattr(leg, "components", ()) or ()):
            return _denied(BoundaryReason.DEGENERATE_LEG, sample_id)
        if not dict(getattr(leg, "source_ref", {}) or {}):
            return _denied(BoundaryReason.DEGENERATE_LEG, sample_id)
        price, qty = getattr(leg, "price_vwap", None), getattr(leg, "qty", None)
        if price is None or qty is None or price <= 0 or qty <= 0:
            # A zero-price/zero-qty leg is representable (contract keeps it
            # classifiable as INVALID) but is not a referenceable fact.
            return _denied(BoundaryReason.DEGENERATE_LEG, sample_id)
    return EconomicEvaluationEligibility(
        status=EvaluationReferenceStatus.ALLOWED,
        reason=BoundaryReason.ELIGIBLE_REAL_FILL,
        economic_sample_id=sample_id,
    )

def can_evaluation_reference_economic_sample(sample: Any) -> bool:
    """Thin bool projection of the boundary predicate (same semantics)."""
    return (
        evaluate_economic_evaluation_boundary(sample).status
        is EvaluationReferenceStatus.ALLOWED
    )

FINDING_STATUSES = ("SUCCESS", "FAIL", "INSUFFICIENT", "UNKNOWN")


def _finding_status(elig) -> str:
    from sigforge.application.economic_evaluation_boundary import BoundaryReason as _BR, EvaluationReferenceStatus as _ST
    if elig.status is _ST.ALLOWED:
        return "SUCCESS"
    if elig.reason in (_BR.PAPER_IS_SIMULATION, _BR.HISTORICAL_IS_RECONSTRUCTION):
        return "INSUFFICIENT"
    if elig.reason in (_BR.NOT_AN_ECONOMIC_SAMPLE, _BR.BAD_SAMPLE_IDENTITY):
        return "UNKNOWN"
    return "FAIL"


def evaluation_finding_for_sample(sample: object) -> dict:
    """M24 minimal adapter: EconomicSample eligibility -> EvaluationFinding dict.

    Pure projection: no Research/Economic mutation, no production side effect.
    UNKNOWN/INSUFFICIENT preserved, never coerced to FAIL production truth.
    """
    elig = evaluate_economic_evaluation_boundary(sample)
    status = _finding_status(elig)
    sample_id = getattr(elig, "economic_sample_id", "") or ""
    return {"status": status, "source_evaluation_identity": BOUNDARY_VERSION, "economic_sample_identity": sample_id, "reason_codes": (str(elig.reason.value if hasattr(elig.reason, "value") else elig.reason),), "policy_reference": "M24-evaluation-evolution-research-intent", "lineage": {"boundary_version": BOUNDARY_VERSION, "sample_id": sample_id}}


def research_intent_for_finding(
    finding: dict,
    *,
    hypothesis_id: str,
    symbol: str,
    timeframe: str,
    bars: int,
    run_root: str | Path,
    research_unit_ref: str,
    producer_identity: str = "m24-evolution-v1",
) -> object:
    """Create a ResearchIntent from a lineage-consistent M24 finding.

    This checks the existing sample ID/lineage fields for consistency, but a
    plain dict is not authenticated or persisted. The canonical research entry
    validates the explicit target before any research action. This helper does
    not persist a finding, schedule research, or launch a run.
    """
    from sigforge.application.canonical_research_entry import ResearchIntent

    lineage = finding.get("lineage") if isinstance(finding, dict) else None
    sample_id = (
        finding.get("economic_sample_identity")
        if isinstance(finding, dict)
        else None
    )
    if (
        not isinstance(finding, dict)
        or finding.get("source_evaluation_identity") != BOUNDARY_VERSION
        or not is_hex64(sample_id)
        or not isinstance(lineage, dict)
        or lineage.get("boundary_version") != BOUNDARY_VERSION
        or lineage.get("sample_id") != sample_id
    ):
        raise ValueError("EVALUATION_FINDING_LINEAGE_INVALID")

    status = str(finding.get("status") or "UNKNOWN").strip().upper()
    if status not in FINDING_STATUSES:
        status = "UNKNOWN"
    return ResearchIntent(
        hypothesis_id=hypothesis_id,
        symbol=symbol,
        timeframe=timeframe,
        bars=bars,
        run_root=run_root,
        research_unit_ref=research_unit_ref,
        producer_identity=f"{producer_identity}:{status}",
    )
