"""HG11 cost eligibility of one HG-13 EconomicSample (read-only integration).

Combines the three approved cost planes into ONE fail-closed verdict about
whether a sample's economics could back certification-grade evidence:

~~~text
execution fee          (execution_fills.fee_usdt)      EXECUTION_TRUTH
realized funding       (funding_truth attribution)     ACCOUNTING_TRUTH
execution slippage     (benchmark_truth attribution)   EXECUTION_TRUTH
        -> cost_provenance boundary (HG11-4 Option A)
        -> ELIGIBLE / NOT_ELIGIBLE / UNKNOWN
~~~

STRICT READ-ONLY WITH RESPECT TO HG-13
--------------------------------------
This module never mutates a sample: ``EconomicSample.state``,
``economic_sample_id``, the lifecycle identity and the canonical sequence are
untouched. A sample that is not ``COMPLETE`` simply cannot be cost-eligible; a
cost that is not authoritative never becomes zero.

It also re-checks the sample's own arithmetic: when a sample is ``COMPLETE`` the
reported per-lifecycle costs must reproduce ``net_bps`` under the frozen HG-13
formula ``(gross - fee - slippage - funding) / entry_notional * 10000``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Sequence

from sigforge.application.benchmark_truth import (
    STATUS_ATTRIBUTED,
    SlippageResult,
    double_count_reasons,
    lifecycle_execution_slippage,
)
from sigforge.application.cost_provenance import (
    CostComponentProvenance,
    evaluate_certification_cost_provenance,
)
from sigforge.application.cost_semantics import (
    SOURCE_ACCOUNTING_TRUTH,
    SOURCE_EXECUTION_TRUTH,
)
from sigforge.application.funding_truth import FundingAttribution, funding_cost_usdt
from sigforge.contracts.economic_sample import EconomicSample

SAMPLE_COST_ELIGIBILITY_VERSION = "hg11-sample-cost-eligibility-v1"

STATUS_ELIGIBLE = "ELIGIBLE"
STATUS_NOT_ELIGIBLE = "NOT_ELIGIBLE"
STATUS_UNKNOWN = "UNKNOWN"

_BPS = Decimal("10000")
_BPS_QUANTUM = Decimal("0.000001")

REASON_SAMPLE_NOT_COMPLETE = "SAMPLE_NOT_COMPLETE"
REASON_FEE_UNKNOWN = "SAMPLE_COST_FEE_UNKNOWN"
REASON_FEE_NON_FINITE = "SAMPLE_COST_FEE_NON_FINITE"
REASON_FUNDING_UNKNOWN = "SAMPLE_COST_FUNDING_UNKNOWN"
REASON_SLIPPAGE_UNKNOWN = "SAMPLE_COST_SLIPPAGE_UNKNOWN"
REASON_NET_BPS_INCONSISTENT = "SAMPLE_NET_BPS_INCONSISTENT_WITH_COSTS"
REASON_NET_BPS_UNAVAILABLE = "SAMPLE_NET_BPS_UNAVAILABLE"
REASON_NOTIONAL_INVALID = "SAMPLE_ENTRY_NOTIONAL_INVALID"

#: HG11-1 Option B (Human approved) - declared here because this gate is exactly
#: where a reconciliation input would otherwise be smuggled into economics.
#:
#: reconciliation stays a point-in-time TRADING SAFETY condition
#: (``truth/verified.py`` -> ``trading_opens_allowed``). It has no
#: lifecycle-level semantics today, therefore "this EconomicSample has been
#: lifecycle-reconciled" is NOT a claim the system can make, and reconciliation
#: is never an input to this verdict.
RECONCILIATION_BOUNDARY: dict[str, Any] = {
    "decision": "HG11-1 Option B (Human approved)",
    "plane": "TRADING_SAFETY",
    "economic_sample_state_input": False,
    "economic_sample_identity_input": False,
    "canonical_economic_binding_input": False,
    "certification_criterion": False,
    "lifecycle_level_reconciliation_available": False,
    "metadata_may_record_status": True,
    "metadata_is_identity": False,
}


@dataclass(frozen=True)
class SampleCostEligibility:
    """Fail-closed verdict for one sample's certification-grade cost eligibility."""

    status: str
    blockers: tuple[str, ...] = field(default=())
    detail: tuple[str, ...] = field(default=())
    lifecycle_ref: str = ""
    net_bps_sample: Decimal | None = None
    net_bps_from_costs: Decimal | None = None
    provenance_blockers: tuple[str, ...] = field(default=())
    version: str = SAMPLE_COST_ELIGIBILITY_VERSION

    @property
    def eligible(self) -> bool:
        return self.status == STATUS_ELIGIBLE

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "blockers": list(self.blockers),
            "detail": list(self.detail),
            "lifecycle_ref": self.lifecycle_ref,
            "net_bps_sample": (
                None if self.net_bps_sample is None else str(self.net_bps_sample)
            ),
            "net_bps_from_costs": (
                None if self.net_bps_from_costs is None else str(self.net_bps_from_costs)
            ),
            "provenance_blockers": list(self.provenance_blockers),
        }


def slippage_bps_to_usdt(
    *, slippage_bps: Decimal | None, entry_notional: Decimal | None
) -> Decimal | None:
    """Convert an execution-slippage bps figure to USDT at the entry notional."""
    if slippage_bps is None or entry_notional is None or entry_notional <= 0:
        return None
    return slippage_bps / _BPS * entry_notional


def expected_net_bps(
    *,
    gross_pnl: Decimal | None,
    fee_usdt: Decimal | None,
    slippage_usdt: Decimal | None,
    funding_cost_usdt: Decimal | None,
    entry_notional: Decimal | None,
) -> Decimal | None:
    """The frozen HG-13 net-bps formula (``None`` when any input is unknown)."""
    values = (gross_pnl, fee_usdt, slippage_usdt, funding_cost_usdt)
    if any(value is None for value in values):
        return None
    if entry_notional is None or entry_notional <= 0:
        return None
    net_pnl = gross_pnl - fee_usdt - slippage_usdt - funding_cost_usdt
    return (net_pnl / entry_notional * _BPS).quantize(
        _BPS_QUANTUM, rounding=ROUND_HALF_EVEN
    )


def evaluate_sample_cost_eligibility(
    *,
    sample: EconomicSample,
    fee_usdt: Decimal | None,
    funding: FundingAttribution | None,
    slippage_entry: SlippageResult | None,
    slippage_exit: SlippageResult | None,
    feedback_components: Sequence[str] = (),
    check_net_bps_consistency: bool = True,
) -> SampleCostEligibility:
    """Decide whether this sample's costs could back certification-grade evidence.

    ``feedback_components`` names any additional cost components being combined
    for the same lifecycle (for example ``spread_assumption``); a measured
    arrival-BBO slippage combined with them is a double count and fails closed.
    """
    blockers: list[str] = []
    detail: list[str] = []
    lifecycle_ref = sample.economic_sample_id

    if sample.state != "COMPLETE":
        blockers.append(REASON_SAMPLE_NOT_COMPLETE)
        detail.append(f"{REASON_SAMPLE_NOT_COMPLETE}:{sample.state}:{sample.reason_code}")

    if fee_usdt is None:
        blockers.append(REASON_FEE_UNKNOWN)
        detail.append(REASON_FEE_UNKNOWN)
    elif not isinstance(fee_usdt, Decimal) or not fee_usdt.is_finite():
        blockers.append(REASON_FEE_NON_FINITE)
        detail.append(REASON_FEE_NON_FINITE)

    funding_value = funding_cost_usdt(funding)
    if funding_value is None:
        blockers.append(REASON_FUNDING_UNKNOWN)
        detail.append(REASON_FUNDING_UNKNOWN)

    lifecycle_slippage = lifecycle_execution_slippage(slippage_entry, slippage_exit)
    if lifecycle_slippage is None:
        blockers.append(REASON_SLIPPAGE_UNKNOWN)
        detail.append(REASON_SLIPPAGE_UNKNOWN)
    elif slippage_entry is not None and slippage_entry.status != STATUS_ATTRIBUTED:
        blockers.append(REASON_SLIPPAGE_UNKNOWN)
        detail.append(REASON_SLIPPAGE_UNKNOWN)

    for reason in double_count_reasons(
        ["execution_slippage", *[str(name) for name in feedback_components]]
    ):
        blockers.append(reason)
        detail.append(reason)

    provenance_blockers: tuple[str, ...] = ()
    if (
        fee_usdt is not None
        and funding_value is not None
        and lifecycle_slippage is not None
    ):
        provenance_verdict = evaluate_certification_cost_provenance(
            [
                CostComponentProvenance(
                    name="execution_fee",
                    source_class=SOURCE_EXECUTION_TRUTH,
                    value_usdt_or_bps=fee_usdt,
                    unit="USDT",
                    lifecycle_ref=lifecycle_ref,
                ),
                CostComponentProvenance(
                    name="realized_funding_cash_flow",
                    source_class=SOURCE_ACCOUNTING_TRUTH,
                    value_usdt_or_bps=funding_value,
                    unit="USDT",
                    lifecycle_ref=lifecycle_ref,
                ),
                CostComponentProvenance(
                    name="execution_slippage",
                    source_class=SOURCE_EXECUTION_TRUTH,
                    value_usdt_or_bps=lifecycle_slippage,
                    unit="bps",
                    lifecycle_ref=lifecycle_ref,
                ),
            ]
        )
        provenance_blockers = provenance_verdict.blockers
        blockers.extend(provenance_verdict.blockers)
        detail.extend(provenance_verdict.detail)

    computed: Decimal | None = None
    if check_net_bps_consistency:
        slippage_usdt = slippage_bps_to_usdt(
            slippage_bps=lifecycle_slippage, entry_notional=sample.entry_notional
        )
        if sample.entry_notional is None or sample.entry_notional <= 0:
            blockers.append(REASON_NOTIONAL_INVALID)
            detail.append(REASON_NOTIONAL_INVALID)
        computed = expected_net_bps(
            gross_pnl=sample.gross_pnl,
            fee_usdt=fee_usdt,
            slippage_usdt=slippage_usdt,
            funding_cost_usdt=funding_value,
            entry_notional=sample.entry_notional,
        )
        if computed is None:
            blockers.append(REASON_NET_BPS_UNAVAILABLE)
            detail.append(REASON_NET_BPS_UNAVAILABLE)
        elif sample.net_bps is None:
            blockers.append(REASON_NET_BPS_UNAVAILABLE)
            detail.append(REASON_NET_BPS_UNAVAILABLE)
        elif Decimal(sample.net_bps) != computed:
            blockers.append(REASON_NET_BPS_INCONSISTENT)
            detail.append(
                f"{REASON_NET_BPS_INCONSISTENT}:{sample.net_bps}!={computed}"
            )

    unique = tuple(dict.fromkeys(blockers))
    if unique:
        status = (
            STATUS_UNKNOWN
            if any(
                reason
                in (
                    REASON_FEE_UNKNOWN,
                    REASON_FUNDING_UNKNOWN,
                    REASON_SLIPPAGE_UNKNOWN,
                    REASON_NET_BPS_UNAVAILABLE,
                )
                for reason in unique
            )
            else STATUS_NOT_ELIGIBLE
        )
    else:
        status = STATUS_ELIGIBLE
    return SampleCostEligibility(
        status=status,
        blockers=unique,
        detail=tuple(detail),
        lifecycle_ref=lifecycle_ref,
        net_bps_sample=None if sample.net_bps is None else Decimal(sample.net_bps),
        net_bps_from_costs=computed,
        provenance_blockers=provenance_blockers,
    )
