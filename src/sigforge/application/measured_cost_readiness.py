"""HG12-C measured lifecycle cost readiness (assembly + data truth matrix).

Combines the HG12-A/B acquisition contracts with the HG-11 eligibility gate:

~~~text
measured fee (execution)  +  realized funding (accounting)  +
entry/exit arrival-BBO slippage (market data, measured)
        -> evaluate_sample_cost_eligibility (HG-11)
        -> READY / NOT_READY / UNKNOWN
~~~

It adds no new success state and no certification wiring: the verdict is a
readiness statement about data, never evidence, and a missing component is never
replaced by a conservative model or a zero.

``real_economic_data_truth()`` renders the honest data-truth matrix
(AVAILABLE / PARTIALLY AVAILABLE / CONTRACT ONLY / NOT AVAILABLE /
DEFERRED HUMAN GATE) so the distinction cannot drift between reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sigforge.application.bbo_truth import (
    EXECUTION_PATH_CAPTURE_STATUS,
    FillArrivalBinding,
)
from sigforge.application.benchmark_truth import STATUS_ATTRIBUTED
from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    SignConventionEvidence,
    adapter_availability,
)
from sigforge.application.funding_truth import FundingAttribution
from sigforge.application.sample_cost_eligibility import (
    STATUS_ELIGIBLE,
    STATUS_UNKNOWN as ELIGIBILITY_UNKNOWN,
    SampleCostEligibility,
    evaluate_sample_cost_eligibility,
)
from sigforge.contracts.economic_sample import EconomicSample

MEASURED_READINESS_VERSION = "hg12-measured-cost-readiness-v1"

STATUS_READY = "READY"
STATUS_NOT_READY = "NOT_READY"
STATUS_UNKNOWN = "UNKNOWN"

AVAILABLE = "AVAILABLE"
PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
CONTRACT_ONLY = "CONTRACT_ONLY"
NOT_AVAILABLE = "NOT_AVAILABLE"
DEFERRED_HUMAN_GATE = "DEFERRED HUMAN GATE"

REASON_FEE_NOT_MEASURED = "MEASURED_FEE_NOT_AUTHORITATIVE"
REASON_FUNDING_NOT_AUTHORITATIVE = "MEASURED_FUNDING_NOT_AUTHORITATIVE"
REASON_FUNDING_SOURCE_UNAVAILABLE = "MEASURED_FUNDING_SOURCE_UNAVAILABLE"
REASON_SIGN_CONVENTION_UNVERIFIED = "MEASURED_FUNDING_SIGN_CONVENTION_UNVERIFIED"
REASON_SLIPPAGE_NOT_MEASURED = "MEASURED_SLIPPAGE_NOT_AUTHORITATIVE"
REASON_BENCHMARK_UNAVAILABLE = "MEASURED_BENCHMARK_NOT_AVAILABLE"
REASON_EXECUTION_PATH_CAPTURE_BLOCKED = "EXECUTION_PATH_CAPTURE_BLOCKED"


@dataclass(frozen=True)
class MeasuredReadinessVerdict:
    status: str
    blockers: tuple[str, ...] = field(default=())
    detail: tuple[str, ...] = field(default=())
    lifecycle_ref: str = ""
    sample_eligibility: SampleCostEligibility | None = None
    version: str = MEASURED_READINESS_VERSION

    @property
    def ready(self) -> bool:
        return self.status == STATUS_READY

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "blockers": list(self.blockers),
            "detail": list(self.detail),
            "lifecycle_ref": self.lifecycle_ref,
            "sample_eligibility": (
                None
                if self.sample_eligibility is None
                else self.sample_eligibility.to_payload()
            ),
        }


def evaluate_measured_cost_readiness(
    *,
    sample: EconomicSample,
    fee_usdt: Decimal | None,
    funding: FundingAttribution | None,
    sign_convention: SignConventionEvidence | None,
    entry_binding: FillArrivalBinding | None,
    exit_binding: FillArrivalBinding | None,
    feedback_components: tuple[str, ...] = (),
) -> MeasuredReadinessVerdict:
    """Assemble the measured component set and decide readiness (fail-closed)."""
    blockers: list[str] = []
    detail: list[str] = []
    lifecycle_ref = sample.economic_sample_id

    if fee_usdt is None:
        blockers.append(REASON_FEE_NOT_MEASURED)
        detail.append(REASON_FEE_NOT_MEASURED)
    if funding is None or not funding.authoritative:
        blockers.append(
            REASON_FUNDING_NOT_AUTHORITATIVE
            if funding is not None
            else REASON_FUNDING_SOURCE_UNAVAILABLE
        )
        detail.append(REASON_FUNDING_SOURCE_UNAVAILABLE)
    if sign_convention is None or not sign_convention.verified:
        blockers.append(REASON_SIGN_CONVENTION_UNVERIFIED)
        detail.append(REASON_SIGN_CONVENTION_UNVERIFIED)

    entry_slippage = None if entry_binding is None else entry_binding.slippage
    exit_slippage = None if exit_binding is None else exit_binding.slippage
    if entry_slippage is None or exit_slippage is None:
        blockers.append(REASON_BENCHMARK_UNAVAILABLE)
        detail.append(REASON_BENCHMARK_UNAVAILABLE)
    elif entry_slippage.status != STATUS_ATTRIBUTED or exit_slippage.status != STATUS_ATTRIBUTED:
        blockers.append(REASON_SLIPPAGE_NOT_MEASURED)
        detail.extend(entry_slippage.reasons)
        detail.extend(exit_slippage.reasons)

    eligibility = evaluate_sample_cost_eligibility(
        sample=sample,
        fee_usdt=fee_usdt,
        funding=funding,
        slippage_entry=entry_slippage,
        slippage_exit=exit_slippage,
        feedback_components=feedback_components,
    )
    blockers.extend(eligibility.blockers)
    detail.extend(eligibility.detail)

    unique = tuple(dict.fromkeys(blockers))
    if not unique and eligibility.status == STATUS_ELIGIBLE:
        status = STATUS_READY
    elif eligibility.status == ELIGIBILITY_UNKNOWN or any(
        reason
        in (
            REASON_FUNDING_SOURCE_UNAVAILABLE,
            REASON_BENCHMARK_UNAVAILABLE,
            REASON_SIGN_CONVENTION_UNVERIFIED,
        )
        for reason in unique
    ):
        status = STATUS_UNKNOWN
    else:
        status = STATUS_NOT_READY
    return MeasuredReadinessVerdict(
        status=status,
        blockers=unique,
        detail=tuple(detail),
        lifecycle_ref=lifecycle_ref,
        sample_eligibility=eligibility,
    )


def measured_component_status() -> dict[str, Any]:
    """Per-component acquisition status (contract vs real data)."""
    funding_status = adapter_availability()
    return {
        "version": MEASURED_READINESS_VERSION,
        "execution_fee": {
            "status": AVAILABLE,
            "source_class": "EXECUTION_TRUTH",
            "note": "execution_fills.fee_usdt exists (HG12-C writes it from the"
            " venue when the seam can resolve it) but the historical rows are"
            " NULL - a column is not a value",
        },
        "realized_funding": {
            "status": NOT_AVAILABLE,
            "source_class": "ACCOUNTING_TRUTH",
            "contract": CONTRACT_ONLY,
            "sign_convention_verified": funding_status["sign_convention_verified"],
            "deferred": funding_status["deferred"],
            "note": "read-only venue income adapter implemented (HG12-A-LIVE,"
            " commit 1c0035d) but NOT wired into any runtime path and no"
            " authoritative income row exists: the last live probe returned"
            " AUTH_ERROR, so this stays NOT_AVAILABLE",
        },
        "arrival_bbo_observation": {
            "status": NOT_AVAILABLE,
            "source_class": "MARKET_DATA",
            "contract": CONTRACT_ONLY,
            "note": "append-only store exists (HG12-B/HG12-C) and the live"
            " collector was exercised against the real venue (commit 706f8c9),"
            " but the canonical store holds no observation and no continuous"
            " capture is deployed",
        },
        "entry_slippage": {"status": NOT_AVAILABLE, "depends_on": "arrival_bbo_observation"},
        "exit_slippage": {"status": NOT_AVAILABLE, "depends_on": "arrival_bbo_observation"},
        "lifecycle_net_cost": {
            "status": NOT_AVAILABLE,
            "depends_on": ["realized_funding", "entry_slippage", "exit_slippage"],
        },
        "economic_sample_producer": {
            "status": NOT_AVAILABLE,
            "note": "the HG12-D consumption bridge exists and fail-closes"
            " (application.lifecycle_consumption), but a sample still needs"
            " every measured component plus a real lifecycle",
        },
    }


def real_economic_data_truth() -> dict[str, Any]:
    """The honest data-truth matrix (never 'contract' dressed as 'data')."""
    components = measured_component_status()
    return {
        "version": MEASURED_READINESS_VERSION,
        "execution_fee_truth": {
            "status": PARTIALLY_AVAILABLE,
            "detail": components["execution_fee"]["note"],
        },
        "realized_funding_truth": {
            "status": NOT_AVAILABLE,
            "detail": components["realized_funding"]["note"],
        },
        "arrival_bbo_truth": {
            "status": NOT_AVAILABLE,
            "detail": components["arrival_bbo_observation"]["note"],
        },
        "entry_slippage_truth": {"status": NOT_AVAILABLE},
        "exit_slippage_truth": {"status": NOT_AVAILABLE},
        "lifecycle_net_cost_truth": {"status": NOT_AVAILABLE},
        "economic_sample_producer_readiness": {
            "status": NOT_AVAILABLE,
            "detail": components["economic_sample_producer"]["note"],
        },
        "execution_path_arrival_capture": {
            "status": DEFERRED_HUMAN_GATE,
            "detail": EXECUTION_PATH_CAPTURE_STATUS,
        },
        "false_statuses_forbidden": {
            "contract_implemented": CONTRACT_ONLY,
            "production_data_available": AVAILABLE,
        },
    }


def sign_convention_is_proven(evidence: SignConventionEvidence | None) -> bool:
    """True only for real account-statement evidence."""
    return bool(
        evidence is not None
        and evidence.verified
        and evidence.evidence_class == EVIDENCE_CLASS_ACCOUNT_STATEMENT
    )
