"""HG11-4 cost provenance boundary (Option A, Human approved).

APPROVED SEMANTICS
------------------

~~~text
Conservative cost is NEVER a certification-grade measured economic cost.
14 / 17 / 18.1 / 18.9 bps  ->  RESEARCH / TCA / CONSERVATIVE MODEL only
22 bps                     ->  threshold (17 conservative TCA + 5 statistical
                               buffer), never a cost term
~~~

This module makes the cost provenance of one lifecycle **machine-distinguishable**
so a conservative-model or market-data number cannot silently appear as measured
economics. It is a contract + validator: it writes nothing, produces no evidence,
and does not touch the Certification Authority, EvidencePackage fingerprint or
any threshold.

PLANE PERMISSION MATRIX
-----------------------

~~~text
EXECUTION_TRUTH      research YES | tca YES | economic_sample YES | certification YES
ACCOUNTING_TRUTH     research YES | tca YES | economic_sample YES | certification YES
MARKET_DATA          research YES | tca YES | economic_sample NO  | certification NO
DERIVED              allowed only when derived EXCLUSIVELY from certification-eligible inputs
CONSERVATIVE_MODEL   research YES | tca YES | economic_sample NO  | certification NO
~~~

DERIVATION RULE: a ``DERIVED`` component is certification-eligible only when
every declared input is itself certification-eligible (recursively). A derived
net edge that silently contains a 17 bps conservative cost therefore remains
non-eligible instead of becoming "measured" by derivation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from sigforge.application.benchmark_truth import double_count_reasons
from sigforge.application.cost_semantics import (
    PLANE_CERTIFICATION_GRADE,
    PLANE_ECONOMIC_SAMPLE,
    PLANE_RESEARCH,
    PLANE_TCA,
    SOURCE_ACCOUNTING_TRUTH,
    SOURCE_CLASSES,
    SOURCE_CONSERVATIVE_MODEL,
    SOURCE_DERIVED,
    SOURCE_EXECUTION_TRUTH,
    SOURCE_MARKET_DATA,
    lookup as lookup_cost_semantics,
)

COST_PROVENANCE_VERSION = "hg11-cost-provenance-v1"

#: Measured components a certification-grade economic sample must declare.
REQUIRED_MEASURED_COMPONENTS: tuple[str, ...] = (
    "execution_fee",
    "realized_funding_cash_flow",
    "execution_slippage",
)

#: The source class each measured component must carry.
REQUIRED_SOURCE_CLASS: dict[str, str] = {
    "execution_fee": SOURCE_EXECUTION_TRUTH,
    "realized_funding_cash_flow": SOURCE_ACCOUNTING_TRUTH,
    "execution_slippage": SOURCE_EXECUTION_TRUTH,
}

# -- reason codes ----------------------------------------------------------

REASON_COMPONENT_UNKNOWN = "COST_COMPONENT_UNKNOWN"
REASON_COMPONENT_NOT_MEASURED = "COST_COMPONENT_NOT_MEASURED"
REASON_SOURCE_CLASS_INVALID = "COST_SOURCE_CLASS_INVALID"
REASON_REQUIRED_MEASURED_MISSING = "COST_REQUIRED_MEASURED_COMPONENT_MISSING"
REASON_DERIVED_INPUT_NOT_ELIGIBLE = "COST_DERIVED_FROM_NON_ELIGIBLE_INPUT"
REASON_DERIVED_INPUTS_MISSING = "COST_DERIVED_INPUTS_MISSING"
REASON_DERIVED_CYCLE = "COST_DERIVED_REFERENCE_CYCLE"
REASON_PLANE_FORBIDDEN = "COST_PLANE_FORBIDDEN_FOR_SOURCE_CLASS"
REASON_DOUBLE_COUNTED = "COST_DOUBLE_COUNTED"
REASON_CONSUMER_NOT_AUTHORIZED = "COST_CONSUMER_NOT_AUTHORIZED"

#: Source classes that may back certification-grade measured economics.
CERTIFICATION_ELIGIBLE_SOURCE_CLASSES = (
    SOURCE_EXECUTION_TRUTH,
    SOURCE_ACCOUNTING_TRUTH,
)


@dataclass(frozen=True)
class CostComponentProvenance:
    """One cost component with its declared source class and value."""

    name: str
    source_class: str
    value_usdt_or_bps: Decimal | None = None
    unit: str = "bps"
    unit_ref: str = ""
    lifecycle_ref: str = ""
    derived_from: tuple[str, ...] = ()
    authority_ref: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source_class": self.source_class,
            "value_usdt_or_bps": (
                None if self.value_usdt_or_bps is None else str(self.value_usdt_or_bps)
            ),
            "unit": self.unit,
            "unit_ref": self.unit_ref,
            "lifecycle_ref": self.lifecycle_ref,
            "derived_from": list(self.derived_from),
            "authority_ref": self.authority_ref,
        }


@dataclass(frozen=True)
class CostProvenanceVerdict:
    ok: bool
    blockers: tuple[str, ...] = field(default=())
    detail: tuple[str, ...] = field(default=())
    eligible_components: tuple[str, ...] = field(default=())
    version: str = COST_PROVENANCE_VERSION

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "ok": self.ok,
            "blockers": list(self.blockers),
            "detail": list(self.detail),
            "eligible_components": list(self.eligible_components),
        }


def plane_permissions() -> dict[str, dict[str, bool]]:
    """The declared plane matrix (data, so it can be asserted and audited)."""
    return {
        SOURCE_EXECUTION_TRUTH: {
            PLANE_RESEARCH: True,
            PLANE_TCA: True,
            PLANE_ECONOMIC_SAMPLE: True,
            PLANE_CERTIFICATION_GRADE: True,
        },
        SOURCE_ACCOUNTING_TRUTH: {
            PLANE_RESEARCH: True,
            PLANE_TCA: True,
            PLANE_ECONOMIC_SAMPLE: True,
            PLANE_CERTIFICATION_GRADE: True,
        },
        SOURCE_MARKET_DATA: {
            PLANE_RESEARCH: True,
            PLANE_TCA: True,
            PLANE_ECONOMIC_SAMPLE: False,
            PLANE_CERTIFICATION_GRADE: False,
        },
        SOURCE_CONSERVATIVE_MODEL: {
            PLANE_RESEARCH: True,
            PLANE_TCA: True,
            PLANE_ECONOMIC_SAMPLE: False,
            PLANE_CERTIFICATION_GRADE: False,
        },
        SOURCE_DERIVED: {
            PLANE_RESEARCH: True,
            PLANE_TCA: True,
            PLANE_ECONOMIC_SAMPLE: False,
            PLANE_CERTIFICATION_GRADE: False,
        },
    }


def is_source_class_allowed(source_class: str, plane: str) -> bool:
    """Static plane permission (``DERIVED`` still needs the input check below)."""
    matrix = plane_permissions()
    return bool(matrix.get(source_class, {}).get(plane, False))


def evaluate_certification_cost_provenance(
    components: Iterable[CostComponentProvenance],
    *,
    plane: str = PLANE_CERTIFICATION_GRADE,
    require_measured_components: bool = True,
) -> CostProvenanceVerdict:
    """Fail-closed verdict: may these costs back certification-grade economics?

    Enforces: known source class, non-unknown value, plane permission, measured
    source class for the required components, absence of conservative/market-data
    cost in a measured plane, DERIVED eligibility (all inputs eligible), and the
    arrival-slippage double-counting rule.
    """
    blockers: list[str] = []
    detail: list[str] = []
    declared: dict[str, CostComponentProvenance] = {}
    for component in components:
        declared[component.name] = component

    for name, component in declared.items():
        if component.source_class not in SOURCE_CLASSES:
            blockers.append(REASON_SOURCE_CLASS_INVALID)
            detail.append(f"{REASON_SOURCE_CLASS_INVALID}:{name}:{component.source_class}")
            continue
        if component.value_usdt_or_bps is None:
            blockers.append(REASON_COMPONENT_UNKNOWN)
            detail.append(f"{REASON_COMPONENT_UNKNOWN}:{name}")
        elif not isinstance(component.value_usdt_or_bps, Decimal) or not (
            component.value_usdt_or_bps.is_finite()
        ):
            blockers.append(REASON_COMPONENT_UNKNOWN)
            detail.append(f"{REASON_COMPONENT_UNKNOWN}:{name}:non_finite")
        if component.source_class == SOURCE_DERIVED:
            derived_reasons = _derived_reasons(
                component, declared, plane=plane, seen=frozenset({name})
            )
            if derived_reasons:
                blockers.extend(derived_reasons)
                detail.extend(
                    f"{reason}:{name}" for reason in derived_reasons
                )
            continue
        if not is_source_class_allowed(component.source_class, plane):
            blockers.append(REASON_PLANE_FORBIDDEN)
            detail.append(f"{REASON_PLANE_FORBIDDEN}:{name}:{component.source_class}")
        if (
            plane in (PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE)
            and component.source_class not in CERTIFICATION_ELIGIBLE_SOURCE_CLASSES
        ):
            blockers.append(REASON_COMPONENT_NOT_MEASURED)
            detail.append(f"{REASON_COMPONENT_NOT_MEASURED}:{name}:{component.source_class}")

    if require_measured_components and plane in (
        PLANE_ECONOMIC_SAMPLE,
        PLANE_CERTIFICATION_GRADE,
    ):
        for name in REQUIRED_MEASURED_COMPONENTS:
            component = declared.get(name)
            if component is None:
                blockers.append(REASON_REQUIRED_MEASURED_MISSING)
                detail.append(f"{REASON_REQUIRED_MEASURED_MISSING}:{name}")
                continue
            expected = REQUIRED_SOURCE_CLASS[name]
            if component.source_class != expected:
                blockers.append(REASON_COMPONENT_NOT_MEASURED)
                detail.append(
                    f"{REASON_COMPONENT_NOT_MEASURED}:{name}:{component.source_class}"
                    f"!={expected}"
                )

    for reason in double_count_reasons(declared):
        blockers.append(REASON_DOUBLE_COUNTED)
        detail.append(reason)

    unique = tuple(dict.fromkeys(blockers))
    eligible = tuple(
        sorted(
            name
            for name, component in declared.items()
            if component.source_class in CERTIFICATION_ELIGIBLE_SOURCE_CLASSES
            and component.value_usdt_or_bps is not None
        )
    )
    return CostProvenanceVerdict(
        ok=not unique, blockers=unique, detail=tuple(detail), eligible_components=eligible
    )


def conservative_cost_semantics_report() -> dict[str, Any]:
    """Option A, recorded mechanically: the conservative numbers stay models."""
    names = (
        "research_cost_14",
        "tca_production_conservative",
        "research_cost_18_1",
        "research_cost_18_9",
        "production_min_edge_22",
    )
    rows: dict[str, Any] = {}
    for name in names:
        entry = lookup_cost_semantics(name)
        if entry is None:
            rows[name] = {"registered": False}
            continue
        rows[name] = {
            "registered": True,
            "source_class": entry.source_class,
            "certification_eligible": entry.certification_eligible,
            "planes": list(entry.planes),
        }
    return {
        "version": COST_PROVENANCE_VERSION,
        "option": "A",
        "conservative_cost_is_measured_certification_cost": False,
        "threshold_is_a_cost": False,
        "entries": rows,
    }


def certification_grade_cost_requirements() -> dict[str, Any]:
    """The measured components (and source classes) certification would require."""
    return {
        "version": COST_PROVENANCE_VERSION,
        "required": {
            name: REQUIRED_SOURCE_CLASS[name] for name in REQUIRED_MEASURED_COMPONENTS
        },
        "plane": PLANE_CERTIFICATION_GRADE,
    }


def _derived_reasons(
    component: CostComponentProvenance,
    declared: Mapping[str, CostComponentProvenance],
    *,
    plane: str,
    seen: frozenset[str],
) -> tuple[str, ...]:
    if not component.derived_from:
        return (REASON_DERIVED_INPUTS_MISSING,)
    reasons: list[str] = []
    for input_name in component.derived_from:
        source = declared.get(input_name)
        if source is None:
            reasons.append(REASON_DERIVED_INPUTS_MISSING)
            continue
        if source.source_class == SOURCE_DERIVED:
            if input_name in seen:
                reasons.append(REASON_DERIVED_CYCLE)
                continue
            nested = _derived_reasons(
                source, declared, plane=plane, seen=seen | {input_name}
            )
            if nested:
                reasons.extend(nested)
            continue
        if not is_source_class_allowed(source.source_class, plane):
            reasons.append(REASON_DERIVED_INPUT_NOT_ELIGIBLE)
    return tuple(dict.fromkeys(reasons))
