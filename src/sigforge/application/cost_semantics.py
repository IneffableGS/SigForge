"""HG-11 economic cost semantics registry + lifecycle cost attribution gate.

SCOPE
-----
Records, as machine-checkable data, what every cost / metric in SigForge really
is: its unit, mathematical definition, producer, SOURCE CLASS, authority,
lifecycle attribution and which planes may consume it. Then it enforces the two
rules that keep conservative or market-data numbers from masquerading as
measured economics:

~~~text
SOURCE CLASS      MODEL / MARKET_DATA must never be presented as ACCOUNTING /
                  EXECUTION truth
NULL vs ZERO      an unknown component is never coerced to zero
~~~

It is a contract + validator. It does not produce evidence, does not read or
write a store, and does not change execution semantics.

AUDIT BASIS (every entry cites the code it was read from; nothing is inferred
from a number's spelling):

* ``canonical_cost.TradingCost``        None == UNKNOWN, ``total_bps`` is None
  when any component is unknown; ``expected_round_trip_cost`` doubles
  fee/spread/slippage/impact (one-leg -> round trip) which is the explicit
  anti-double-count contract; ``realized_round_trip_cost`` leaves spread/impact
  UNKNOWN unless a benchmark bid/ask exists.
* ``research.validation.base_round_trip_cost_bps()``   18.1 bps
  = 2 x (fee 5 + spread 2 + slippage 2) + precision 0.1, funding EXCLUDED.
* ``research.validation.default_trading_cost_bps(h)``  base + funding(h):
  18.85 (h6) / 19.6 (h12) / 21.1 (h24) - the report's "18.9-21.1" cost range.
* ``evidence_pipeline.conservative_tca()``  10.0 + 1.5 + 3.0 + 1.5 + 0.5 + 0.5
  = 17.0 bps = ``PRODUCTION_CONSERVATIVE_TCA_BPS``; + 5.0 statistical buffer =
  22.0 = ``PRODUCTION_MIN_EDGE_BPS``.
* ``scripts/research/rg05_v2_execute.py`` / ``rg06_execute.py``  ``COST_RT =
  0.0014`` (14 bps round trip, funding excluded) frozen by the RG-05 v2 / RG-06
  evaluation contract.
* ``execution_fills.fee_usdt`` (venue fee, nullable) and
  ``OrderResult.fee_usdt`` ("Real exchange fee charged for this execution, when
  known") are the only execution-truth cost inputs; the runtime store has no
  funding or per-lifecycle slippage column at all.

NOT DECIDED HERE (reported as human-gate items, never assumed): see
:data:`HUMAN_GATE_ITEMS`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

COST_SEMANTICS_VERSION = "hg11-cost-semantics-v1"

# -- source classes (the five categories a cost can belong to) --------------

SOURCE_EXECUTION_TRUTH = "EXECUTION_TRUTH"
SOURCE_ACCOUNTING_TRUTH = "ACCOUNTING_TRUTH"
SOURCE_MARKET_DATA = "MARKET_DATA"
SOURCE_DERIVED = "DERIVED"
SOURCE_CONSERVATIVE_MODEL = "CONSERVATIVE_MODEL"

SOURCE_CLASSES = (
    SOURCE_EXECUTION_TRUTH,
    SOURCE_ACCOUNTING_TRUTH,
    SOURCE_MARKET_DATA,
    SOURCE_DERIVED,
    SOURCE_CONSERVATIVE_MODEL,
)

#: Source classes that may back a certification-grade economic cost.
AUTHORITATIVE_SOURCE_CLASSES = (SOURCE_EXECUTION_TRUTH, SOURCE_ACCOUNTING_TRUTH)

# -- usage planes ----------------------------------------------------------

PLANE_RESEARCH = "RESEARCH"
PLANE_TCA = "TCA"
PLANE_ECONOMIC_SAMPLE = "ECONOMIC_SAMPLE"
PLANE_CERTIFICATION_GRADE = "CERTIFICATION_GRADE"

PLANES = (PLANE_RESEARCH, PLANE_TCA, PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE)

# -- availability ----------------------------------------------------------

AVAILABILITY_AVAILABLE = "AVAILABLE"
AVAILABILITY_NOT_AVAILABLE = "NOT_AVAILABLE"
AVAILABILITY_MODEL_ONLY = "MODEL_ONLY"

# -- reason codes ----------------------------------------------------------

REASON_COMPONENT_UNREGISTERED = "COST_COMPONENT_UNREGISTERED"
REASON_UNKNOWN_NOT_ZERO = "COST_UNKNOWN_NOT_ZERO"
REASON_SOURCE_CLASS_NOT_AUTHORITATIVE = "COST_SOURCE_CLASS_NOT_AUTHORITATIVE"
REASON_NOT_AVAILABLE = "COST_NOT_AVAILABLE"
REASON_DOUBLE_COUNTED = "COST_DOUBLE_COUNTED"
REASON_NOT_LIFECYCLE_BOUND = "COST_NOT_LIFECYCLE_BOUND"
REASON_AGGREGATE_NOT_ALLOCATABLE = "COST_AGGREGATE_NOT_ALLOCATABLE"
REASON_UNIT_MISMATCH = "COST_UNIT_MISMATCH"
REASON_PLANE_NOT_PERMITTED = "COST_PLANE_NOT_PERMITTED"
REASON_REQUIRED_COMPONENT_MISSING = "COST_REQUIRED_COMPONENT_MISSING"

#: Measured cost components an EconomicSample / certification-grade attribution
#: must declare (availability today: fee only).
REQUIRED_ECONOMIC_SAMPLE_COMPONENTS = (
    "execution_fee",
    "realized_funding_cash_flow",
    "execution_slippage",
)


@dataclass(frozen=True)
class CostSemantics:
    """One cost / metric's canonical semantics."""

    name: str
    unit: str
    definition: str
    producer_ref: str
    source_class: str
    authority: str
    lifecycle_attribution: str
    planes: tuple[str, ...]
    availability: str
    certification_eligible: bool
    all_in: bool = False
    sub_components: tuple[str, ...] = ()
    notes: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "unit": self.unit,
            "definition": self.definition,
            "producer_ref": self.producer_ref,
            "source_class": self.source_class,
            "authority": self.authority,
            "lifecycle_attribution": self.lifecycle_attribution,
            "planes": list(self.planes),
            "availability": self.availability,
            "certification_eligible": self.certification_eligible,
            "all_in": self.all_in,
            "sub_components": list(self.sub_components),
            "notes": self.notes,
        }


_BPS = "bps"
_USDT = "USDT"

COST_SEMANTICS_REGISTRY: tuple[CostSemantics, ...] = (
    CostSemantics(
        name="execution_fee",
        unit=_USDT,
        definition="venue fee actually charged for one fill (fee_usdt)",
        producer_ref="layer5_execution/exchange/binance._resolve_execution_truth",
        source_class=SOURCE_EXECUTION_TRUTH,
        authority="venue order/fill response; NULL means UNKNOWN, never 0",
        lifecycle_attribution="per fill -> entry/exit legs of one lifecycle",
        planes=PLANES,
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=True,
        notes="only measured cost component that exists in the runtime store today;"
        " values are NULL for both stored fills",
    ),
    CostSemantics(
        name="maker_fee_assumption",
        unit=_BPS,
        definition="published maker fee schedule used as an assumption",
        producer_ref="(no code representation)",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="exchange fee schedule, not this account's observed maker fills",
        lifecycle_attribution="none (no maker fills observed)",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        notes="no maker/taker distinction exists in the code; only the taker"
        " schedule is quoted in assumptions",
    ),
    CostSemantics(
        name="taker_fee_assumption",
        unit=_BPS,
        definition="2 x 5.0 bps VIP0 taker fee (entry + exit)",
        producer_ref="evidence_pipeline.conservative_tca (fee_rt_bps=10.0)",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="binance_fee_schedule_vip0_taker_0.05pct (declared assumption)",
        lifecycle_attribution="round trip (2 x one leg)",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
    ),
    CostSemantics(
        name="funding_rate",
        unit=_BPS,
        definition="funding_rate x holding_frac x 10000, signed by side",
        producer_ref="layer1_data/sources/funding.py; alpha.canonical_cost.funding_cost_bps",
        source_class=SOURCE_MARKET_DATA,
        authority="exchange funding-rate feed (a rate, not a cash flow)",
        lifecycle_attribution="per bar / per funding interval crossed",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
        notes="MUST NOT be presented as realized funding",
    ),
    CostSemantics(
        name="realized_funding_cash_flow",
        unit=_USDT,
        definition="funding actually paid/received by this account over the lifecycle",
        producer_ref="(no venue income adapter exists; no fetch_income anywhere)",
        source_class=SOURCE_ACCOUNTING_TRUTH,
        authority="venue income / account statement",
        lifecycle_attribution="all funding events inside [entry_ts, exit_ts]",
        planes=(PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE),
        availability=AVAILABILITY_NOT_AVAILABLE,
        certification_eligible=True,
        notes="T1-PnL closure (2026-09-02) records realized funding as"
        " NOT VERIFIED / EVIDENCE MISSING, deferred to its own Human Gate",
    ),
    CostSemantics(
        name="spread_market_data",
        unit=_BPS,
        definition="(ask - bid) / bid (or mid) x 10000 at a point in time",
        producer_ref="research_data/orderbook_bbo.py; layer2_factor/orderbook.py",
        source_class=SOURCE_MARKET_DATA,
        authority="venue BBO snapshot / provider",
        lifecycle_attribution="point-in-time; not bound to a fill",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
    ),
    CostSemantics(
        name="spread_assumption",
        unit=_BPS,
        definition="2 x one-leg half-spread assumption",
        producer_ref="evidence_pipeline.conservative_tca (spread_bps=1.5);"
        " research.validation.base_round_trip_cost_bps (2 bps/leg)",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="declared assumption (conservative percentiles)",
        lifecycle_attribution="round trip (2 x one leg)",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        notes="2026-08-26 reality-semantics audit confirmed there is no"
        " double counting between this assumption and venue spread",
    ),
    CostSemantics(
        name="execution_slippage",
        unit=_BPS,
        definition="abs(fill_price - benchmark_price) / benchmark_price x 10000,"
        " summed over entry and exit legs",
        producer_ref="alpha.canonical_cost.LegExecution.slippage_bps"
        " + realized_round_trip_cost",
        source_class=SOURCE_EXECUTION_TRUTH,
        authority="requires a per-fill benchmark (arrival/mid); with no benchmark"
        " the value is UNKNOWN",
        lifecycle_attribution="per fill -> summed over the lifecycle legs",
        planes=(PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE),
        availability=AVAILABILITY_NOT_AVAILABLE,
        certification_eligible=True,
        notes="no benchmark is stored per fill, so the per-lifecycle value is"
        " NOT AVAILABLE; bridge.fill_events.slippage_bps is a paper-bridge"
        " parameter hardcoded to 0.0 and is not economic truth",
    ),
    CostSemantics(
        name="market_impact_estimate",
        unit=_BPS,
        definition="small-notional impact assumption",
        producer_ref="evidence_pipeline.conservative_tca (impact_bps=0.5)",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="declared assumption",
        lifecycle_attribution="round trip",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
    ),
    CostSemantics(
        name="tca_production_conservative",
        unit=_BPS,
        definition="10.0 fee + 1.5 spread + 3.0 slippage + 1.5 funding"
        " + 0.5 impact + 0.5 precision = 17.0",
        producer_ref="evidence_pipeline.conservative_tca;"
        " production_contract.PRODUCTION_CONSERVATIVE_TCA_BPS",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="conservative_estimate (declared); NOT observed live fills",
        lifecycle_attribution="per round trip (model), used as a cost term in the"
        " edge gate",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        all_in=True,
        sub_components=(
            "taker_fee_assumption",
            "spread_assumption",
            "execution_slippage",
            "funding_rate",
            "market_impact_estimate",
        ),
    ),
    CostSemantics(
        name="research_cost_18_1",
        unit=_BPS,
        definition="2 x (fee 5 + spread 2 + slippage 2) + precision 0.1 = 18.1"
        " (funding excluded)",
        producer_ref="research.validation.base_round_trip_cost_bps",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="declared research cost contract (hypothetical spread/slippage)",
        lifecycle_attribution="round trip",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        all_in=True,
        sub_components=(
            "taker_fee_assumption",
            "spread_assumption",
            "execution_slippage",
        ),
    ),
    CostSemantics(
        name="research_cost_18_9",
        unit=_BPS,
        definition="18.85 bps = base 18.1 + funding(h6) 0.75; reported as 18.9"
        " in the 2026-08-21 Phase-10C closure (range 18.9-21.1 = h6..h24)",
        producer_ref="research.validation.default_trading_cost_bps(horizon)",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="declared research cost contract; report figure, not a constant",
        lifecycle_attribution="round trip + funding over the horizon",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        all_in=True,
        sub_components=("research_cost_18_1", "funding_rate"),
        notes="no code symbol named 18.9 exists: it is default_trading_cost_bps(6)"
        " rendered to one decimal in a research report",
    ),
    CostSemantics(
        name="research_cost_14",
        unit=_BPS,
        definition="14 bps round trip, funding excluded",
        producer_ref="scripts/research/rg05_v2_execute.py / rg06_execute.py"
        " (COST_RT = 0.0014); RG-05 v2 research contract",
        source_class=SOURCE_CONSERVATIVE_MODEL,
        authority="research-unit evaluation contract (frozen per unit)",
        lifecycle_attribution="per active observation of a research unit",
        planes=(PLANE_RESEARCH, PLANE_TCA),
        availability=AVAILABILITY_MODEL_ONLY,
        certification_eligible=False,
        all_in=True,
    ),
    CostSemantics(
        name="gross_pnl",
        unit=_USDT,
        definition="signed price difference x quantity, before any cost",
        producer_ref="application.economic_lifecycle.build_sample_from_fills",
        source_class=SOURCE_DERIVED,
        authority="derived from execution truth",
        lifecycle_attribution="per lifecycle",
        planes=PLANES,
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
    ),
    CostSemantics(
        name="net_pnl",
        unit=_USDT,
        definition="gross_pnl - fee - slippage - funding",
        producer_ref="application.economic_lifecycle (net_pnl);"
        " application.pnl_truth.derive_position_pnl",
        source_class=SOURCE_DERIVED,
        authority="derived; None while any component is unknown",
        lifecycle_attribution="per lifecycle",
        planes=PLANES,
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
    ),
    CostSemantics(
        name="net_bps",
        unit=_BPS,
        definition="net_pnl / entry_notional x 10000 (HG-09 statistical unit)",
        producer_ref="application.economic_lifecycle.build_sample_from_fills",
        source_class=SOURCE_DERIVED,
        authority="derived; HG-13 identity-bearing sample economics",
        lifecycle_attribution="per lifecycle",
        planes=PLANES,
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
    ),
    CostSemantics(
        name="production_min_edge_22",
        unit=_BPS,
        definition="17.0 conservative TCA + 5.0 buffer = 22.0 per-trade gross edge requirement",
        producer_ref="production_contract.PRODUCTION_MIN_EDGE_BPS",
        source_class=SOURCE_DERIVED,
        authority="governance threshold (NOT a cost component)",
        lifecycle_attribution=(
            "per trade: expected net edge after cost >= 22 - 17 = 5 (PRODUCTION_EDGE_BUFFER_BPS); "
            "certification no longer compares a CI low with it (layered standard, CHG-2026-11-012)"
        ),
        planes=(PLANE_RESEARCH, PLANE_TCA, PLANE_CERTIFICATION_GRADE),
        availability=AVAILABILITY_AVAILABLE,
        certification_eligible=False,
        notes="a threshold, never a cost term to be added to a sample",
    ),
)

#: Semantics that are genuinely undetermined today. Reported, never assumed.
HUMAN_GATE_ITEMS: tuple[dict[str, str], ...] = (
    {
        "id": "RECONCILIATION_PRECONDITION",
        "question": "Must a certification-grade EconomicSample require"
        " reconciliation = COMPLETE?",
        "current_evidence": "TruthSnapshot.reconciliation_pass gates trading OPENS"
        " (truth/trading_opens_allowed); no contract makes reconciliation an input"
        " to EconomicSample formation",
        "status": "DECIDED: HG11-1 Option B - reconciliation stays in the"
        " TRADING_SAFETY plane and is not an input to sample state, identity,"
        " the section 10 binding or certification",
    },
    {
        "id": "REALIZED_FUNDING_SOURCE",
        "question": "Which venue income source supplies realized funding per lifecycle?",
        "current_evidence": "no fetch_income / fundingFee adapter exists; T1-PnL"
        " closure records it as EVIDENCE MISSING",
        "status": "DECIDED: HG11-2 Option A - venue income history is the only"
        " accounting truth; the live adapter stays DEFERRED (permissions)",
    },
    {
        "id": "PER_LIFECYCLE_SLIPPAGE_BENCHMARK",
        "question": "Which benchmark (decision mid / arrival mid / arrival BBO)"
        " defines execution slippage?",
        "current_evidence": "canonical_cost.LegExecution takes a benchmark_price"
        " argument but no per-fill benchmark is stored",
        "status": "DECIDED: HG11-3 Option C - arrival-time BBO, directionally"
        " signed; a collector stays DEFERRED",
    },
    {
        "id": "CONSERVATIVE_COST_IN_CERTIFICATION",
        "question": "May a CONSERVATIVE_MODEL cost ever satisfy a"
        " certification-grade measured cost requirement?",
        "current_evidence": "T1-PnL closure: PARTIAL must not enter certification-grade"
        " realized evidence; DEC-CERTAUTH keeps 14/17/18.1 roles distinct",
        "status": "DECIDED: HG11-4 Option A - no; conservative cost stays a"
        " research/TCA model and 22 bps stays a threshold",
    },
)


@dataclass(frozen=True)
class CostComponentValue:
    """One cost component as declared by a producer/attribution attempt."""

    name: str
    value: Any = None
    unit: str = _BPS
    allocation: str = "per_lifecycle"


@dataclass(frozen=True)
class CostAttributionVerdict:
    ok: bool
    blockers: tuple[str, ...] = field(default=())
    detail: tuple[str, ...] = field(default=())
    version: str = COST_SEMANTICS_VERSION

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "ok": self.ok,
            "blockers": list(self.blockers),
            "detail": list(self.detail),
        }


def lookup(name: str) -> CostSemantics | None:
    for entry in COST_SEMANTICS_REGISTRY:
        if entry.name == name:
            return entry
    return None


def certification_eligible_components() -> tuple[CostSemantics, ...]:
    """Components that could back certification-grade evidence *in principle*."""
    return tuple(
        entry
        for entry in COST_SEMANTICS_REGISTRY
        if entry.certification_eligible
        and entry.source_class in AUTHORITATIVE_SOURCE_CLASSES
    )


def measured_cost_availability() -> dict[str, str]:
    """Which certification-eligible components are actually available today."""
    return {entry.name: entry.availability for entry in certification_eligible_components()}


def validate_cost_attribution(
    components: Iterable[CostComponentValue],
    *,
    lifecycle_ref: str = "",
    plane: str = PLANE_ECONOMIC_SAMPLE,
) -> CostAttributionVerdict:
    """Fail-closed validation of one lifecycle's cost attribution.

    Rejects: unregistered components, unknown values presented as zero, source
    classes that may not back the requested plane, components that are not
    available, account-level aggregates allocated to a lifecycle, unit
    mismatches, and double counting (an all-in cost plus its own sub-components).
    """
    if plane not in PLANES:
        return CostAttributionVerdict(ok=False, blockers=(REASON_PLANE_NOT_PERMITTED,))

    blockers: list[str] = []
    detail: list[str] = []
    if not str(lifecycle_ref).strip():
        blockers.append(REASON_NOT_LIFECYCLE_BOUND)
        detail.append(REASON_NOT_LIFECYCLE_BOUND)

    declared: dict[str, CostComponentValue] = {}
    for component in components:
        entry = lookup(component.name)
        if entry is None:
            blockers.append(REASON_COMPONENT_UNREGISTERED)
            detail.append(f"{REASON_COMPONENT_UNREGISTERED}:{component.name}")
            continue
        declared[component.name] = component

        if component.value is None:
            blockers.append(REASON_UNKNOWN_NOT_ZERO)
            detail.append(f"{REASON_UNKNOWN_NOT_ZERO}:{component.name}")
        if component.unit != entry.unit:
            blockers.append(REASON_UNIT_MISMATCH)
            detail.append(f"{REASON_UNIT_MISMATCH}:{component.name}:{component.unit}")
        if component.allocation not in ("per_lifecycle", "per_fill"):
            blockers.append(REASON_AGGREGATE_NOT_ALLOCATABLE)
            detail.append(f"{REASON_AGGREGATE_NOT_ALLOCATABLE}:{component.name}")
        if plane not in entry.planes:
            blockers.append(REASON_PLANE_NOT_PERMITTED)
            detail.append(f"{REASON_PLANE_NOT_PERMITTED}:{component.name}:{plane}")
        if (
            plane in (PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE)
            and entry.source_class not in AUTHORITATIVE_SOURCE_CLASSES
        ):
            blockers.append(REASON_SOURCE_CLASS_NOT_AUTHORITATIVE)
            detail.append(
                f"{REASON_SOURCE_CLASS_NOT_AUTHORITATIVE}:{component.name}"
                f":{entry.source_class}"
            )
        # MODEL_ONLY is the expected state for research/TCA planes; a measured
        # plane is the one that must refuse it.
        if (
            plane in (PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE)
            and entry.availability != AVAILABILITY_AVAILABLE
        ):
            blockers.append(REASON_NOT_AVAILABLE)
            detail.append(f"{REASON_NOT_AVAILABLE}:{component.name}:{entry.availability}")

    for name, component in declared.items():
        entry = lookup(name)
        if entry is None or not entry.all_in:
            continue
        overlapping = [
            sub
            for sub in entry.sub_components
            if sub in declared and lookup(sub) is not None
            and lookup(sub).source_class != SOURCE_DERIVED
        ]
        if overlapping:
            blockers.append(REASON_DOUBLE_COUNTED)
            detail.append(f"{REASON_DOUBLE_COUNTED}:{name}:{sorted(overlapping)}")

    if plane in (PLANE_ECONOMIC_SAMPLE, PLANE_CERTIFICATION_GRADE):
        for name in REQUIRED_ECONOMIC_SAMPLE_COMPONENTS:
            if name not in declared:
                blockers.append(REASON_REQUIRED_COMPONENT_MISSING)
                detail.append(f"{REASON_REQUIRED_COMPONENT_MISSING}:{name}")

    unique = tuple(dict.fromkeys(blockers))
    return CostAttributionVerdict(ok=not unique, blockers=unique, detail=tuple(detail))


def economic_sample_cost_requirements() -> dict[str, Any]:
    """The measured cost components an EconomicSample needs, and their status."""
    required = REQUIRED_ECONOMIC_SAMPLE_COMPONENTS
    entries = {name: lookup(name) for name in required}
    return {
        "version": COST_SEMANTICS_VERSION,
        "required": {
            name: {
                "source_class": entry.source_class,
                "availability": entry.availability,
            }
            for name, entry in entries.items()
            if entry is not None
        },
        "available": all(
            entry is not None and entry.availability == AVAILABILITY_AVAILABLE
            for entry in entries.values()
        ),
        "unavailable": sorted(
            name
            for name, entry in entries.items()
            if entry is None or entry.availability != AVAILABILITY_AVAILABLE
        ),
    }


# ---------------------------------------------------------------------------
# Batch 1: additive research-engine cost binding (reuses COST_SEMANTICS_REGISTRY)
# ---------------------------------------------------------------------------

COST_STATUS_MEASURED = "MEASURED"
COST_STATUS_CALIBRATED = "CALIBRATED"
COST_STATUS_ASSUMED = "ASSUMED"
COST_STATUS_HYPOTHETICAL = "HYPOTHETICAL"
COST_STATUS_NOT_MODELED = "NOT_MODELED"

COST_STATUSES = (
    COST_STATUS_MEASURED,
    COST_STATUS_CALIBRATED,
    COST_STATUS_ASSUMED,
    COST_STATUS_HYPOTHETICAL,
    COST_STATUS_NOT_MODELED,
)

RESEARCH_COST_COMPONENTS = (
    "fee",
    "slippage",
    "spread",
    "market_impact",
    "funding",
    "borrowing",
)


@dataclass(frozen=True)
class ResearchCostItem:
    """Explicit cost-status binding for one component of a research engine run."""

    component: str
    status: str
    value_bps: float | None = None
    registry_ref: str | None = None
    source_class: str | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        if self.status not in COST_STATUSES:
            raise ValueError(f"invalid cost status: {self.status!r}")
        if self.status == COST_STATUS_NOT_MODELED and self.value_bps is not None:
            raise ValueError("NOT_MODELED cost item must have value_bps=None, never 0.0")
        if self.registry_ref is not None and lookup(self.registry_ref) is None:
            raise ValueError(f"unregistered cost_semantics ref: {self.registry_ref!r}")
        if self.source_class is not None and self.source_class not in SOURCE_CLASSES:
            raise ValueError(f"invalid source_class: {self.source_class!r}")

    def to_payload(self) -> dict[str, Any]:
        return {
            "component": self.component,
            "status": self.status,
            "value_bps": self.value_bps,
            "registry_ref": self.registry_ref,
            "source_class": self.source_class,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class ResearchCostBinding:
    """Anti-double-counting cost provenance binding for one exploratory engine."""

    engine_id: str
    items: tuple[ResearchCostItem, ...]
    plane: str = PLANE_RESEARCH
    registry_version: str = COST_SEMANTICS_VERSION
    notes: str = ""

    def __post_init__(self) -> None:
        if self.plane not in PLANES:
            raise ValueError(f"{REASON_PLANE_NOT_PERMITTED}:{self.plane}")
        seen: set[str] = set()
        active_refs: set[str] = set()
        for item in self.items:
            if item.component in seen:
                raise ValueError(f"duplicate cost component: {item.component!r}")
            seen.add(item.component)
            if item.status != COST_STATUS_NOT_MODELED and item.registry_ref:
                active_refs.add(item.registry_ref)
        for ref in active_refs:
            entry = lookup(ref)
            if entry is not None and entry.all_in:
                overlapping = [sub for sub in entry.sub_components if sub in active_refs]
                if overlapping:
                    raise ValueError(f"{REASON_DOUBLE_COUNTED}:{ref}:{sorted(overlapping)}")

    def by_component(self) -> dict[str, ResearchCostItem]:
        return {item.component: item for item in self.items}

    def unmodeled_components(self) -> tuple[str, ...]:
        return tuple(
            item.component for item in self.items if item.status == COST_STATUS_NOT_MODELED
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "engine_id": self.engine_id,
            "plane": self.plane,
            "registry_version": self.registry_version,
            "items": [item.to_payload() for item in self.items],
            "unmodeled_components": list(self.unmodeled_components()),
            "notes": self.notes,
        }


def _opt_nonneg_float(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def build_research_cost_binding(
    engine_id: str, config: Mapping[str, Any] | None = None
) -> ResearchCostBinding:
    """Map an exploratory engine's configuration into a registry-backed ResearchCostBinding."""
    cfg = dict(config or {})
    if engine_id in ("weekly_backtest/1", "model_experiment/1"):
        per_side = _opt_nonneg_float(cfg.get("cost_bps_per_side"))
        if per_side is None:
            per_side = _opt_nonneg_float((cfg.get("book") or {}).get("cost_bps_per_side"))
        if per_side is None:
            per_side = 8.5
        fee_item = ResearchCostItem(
            component="fee",
            status=COST_STATUS_CALIBRATED if per_side > 0 else COST_STATUS_NOT_MODELED,
            value_bps=per_side if per_side > 0 else None,
            registry_ref="taker_fee_assumption" if per_side > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if per_side > 0 else None,
            notes="per-side blended turnover cost (fee+spread+slippage); weekly engine also reports 2x",
        )
        funding_item = ResearchCostItem(
            component="funding",
            status=COST_STATUS_CALIBRATED,
            value_bps=None,
            registry_ref="funding_rate",
            source_class=SOURCE_MARKET_DATA,
            notes="market-data historical funding_rates summed per week (missing symbol records treated as 0 in legacy weekly engine)",
        )
        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                ResearchCostItem(
                    component="slippage",
                    status=COST_STATUS_NOT_MODELED,
                    value_bps=None,
                    notes="not separately itemized; blended inside cost_bps_per_side",
                ),
                ResearchCostItem(
                    component="spread",
                    status=COST_STATUS_NOT_MODELED,
                    value_bps=None,
                    notes="not separately itemized; blended inside cost_bps_per_side",
                ),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                funding_item,
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes="weekly portfolio engine binds blended per-side cost + historical funding rates",
        )

    if engine_id == "intraday_backtest/1":
        inst = dict(cfg.get("instrument") or cfg)
        comm_bps = _opt_nonneg_float(inst.get("commission_bps")) or 0.0
        comm_unit = _opt_nonneg_float(inst.get("commission_per_unit")) or 0.0
        slip_bps = _opt_nonneg_float(inst.get("slippage_bps")) or 0.0
        slip_ticks = _opt_nonneg_float(inst.get("slippage_ticks")) or 0.0
        fund_8h = _opt_nonneg_float(inst.get("funding_bps_per_8h")) or 0.0

        if comm_bps > 0:
            fee_item = ResearchCostItem(
                component="fee",
                status=COST_STATUS_ASSUMED,
                value_bps=comm_bps,
                registry_ref="taker_fee_assumption",
                source_class=SOURCE_CONSERVATIVE_MODEL,
                notes="per-side commission_bps configured on InstrumentSpec",
            )
        elif comm_unit > 0:
            fee_item = ResearchCostItem(
                component="fee",
                status=COST_STATUS_ASSUMED,
                value_bps=None,
                registry_ref="taker_fee_assumption",
                source_class=SOURCE_CONSERVATIVE_MODEL,
                notes=f"per-unit commission_per_unit={comm_unit} configured on InstrumentSpec",
            )
        else:
            fee_item = ResearchCostItem(
                component="fee",
                status=COST_STATUS_NOT_MODELED,
                value_bps=None,
                notes="commission_bps and commission_per_unit are 0",
            )

        if slip_bps > 0:
            slip_item = ResearchCostItem(
                component="slippage",
                status=COST_STATUS_ASSUMED,
                value_bps=slip_bps,
                registry_ref="spread_assumption",
                source_class=SOURCE_CONSERVATIVE_MODEL,
                notes="per-side slippage_bps configured on InstrumentSpec",
            )
        elif slip_ticks > 0:
            slip_item = ResearchCostItem(
                component="slippage",
                status=COST_STATUS_ASSUMED,
                value_bps=None,
                registry_ref="spread_assumption",
                source_class=SOURCE_CONSERVATIVE_MODEL,
                notes=f"slippage_ticks={slip_ticks} configured on InstrumentSpec",
            )
        else:
            slip_item = ResearchCostItem(
                component="slippage",
                status=COST_STATUS_NOT_MODELED,
                value_bps=None,
                notes="slippage_bps and slippage_ticks are 0",
            )

        if fund_8h > 0:
            fund_item = ResearchCostItem(
                component="funding",
                status=COST_STATUS_ASSUMED,
                value_bps=fund_8h,
                registry_ref="funding_rate",
                source_class=SOURCE_MARKET_DATA,
                notes="constant funding_bps_per_8h assumption (hardcoded 8h boundary crossing)",
            )
        else:
            fund_item = ResearchCostItem(
                component="funding",
                status=COST_STATUS_NOT_MODELED,
                value_bps=None,
                notes="funding_bps_per_8h is 0 or explicitly NOT_MODELED (Phase 2)",
            )

        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                slip_item,
                ResearchCostItem(component="spread", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                fund_item,
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes="intraday InstrumentSpec defaults zero components to NOT_MODELED (never treated as 0 measured cost)",
        )

    if engine_id == "factor_portfolio_backtest/1":
        turn_bps = _opt_nonneg_float(cfg.get("turnover_cost_bps"))
        if turn_bps is None:
            turn_bps = 5.0
        fee_item = ResearchCostItem(
            component="fee",
            status=COST_STATUS_HYPOTHETICAL if turn_bps > 0 else COST_STATUS_NOT_MODELED,
            value_bps=turn_bps if turn_bps > 0 else None,
            registry_ref="taker_fee_assumption" if turn_bps > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if turn_bps > 0 else None,
            notes="turnover_cost_bps applied to set-symmetric-difference turnover",
        )
        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                ResearchCostItem(component="slippage", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="spread", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="funding", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes="factor portfolio backtest models turnover cost only",
        )

    if engine_id == "deep_sequence_torch/1":
        per_side = _opt_nonneg_float(cfg.get("cost_bps_per_side"))
        if per_side is None:
            per_side = 4.0
        fee_item = ResearchCostItem(
            component="fee",
            status=COST_STATUS_ASSUMED if per_side > 0 else COST_STATUS_NOT_MODELED,
            value_bps=per_side if per_side > 0 else None,
            registry_ref="taker_fee_assumption" if per_side > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if per_side > 0 else None,
            notes="per-side turnover cost on tanh(pred) position changes (1x and 2x reported)",
        )
        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                ResearchCostItem(component="slippage", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="spread", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="funding", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes="deep sequence walk-forward models per-side turnover cost only",
        )

    if engine_id in ("stat_arb_pairs/1", "stat_arb_portfolio/1"):
        per_side = _opt_nonneg_float(cfg.get("cost_bps_per_side"))
        if per_side is None:
            per_side = _opt_nonneg_float((cfg.get("base_spec_kwargs") or {}).get("cost_bps_per_side"))
        if per_side is None:
            per_side = 8.5
        fee_item = ResearchCostItem(
            component="fee",
            status=COST_STATUS_ASSUMED if per_side > 0 else COST_STATUS_NOT_MODELED,
            value_bps=per_side if per_side > 0 else None,
            registry_ref="taker_fee_assumption" if per_side > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if per_side > 0 else None,
            notes="per-side turnover cost across both legs (1x and 2x reported)",
        )
        funding_item = (
            ResearchCostItem(
                component="funding",
                status=COST_STATUS_CALIBRATED,
                value_bps=None,
                registry_ref="funding_rate",
                source_class=SOURCE_MARKET_DATA,
                notes="dual-leg funding settlements accrued over active spread windows",
            )
            if cfg.get("funding_modeled")
            else ResearchCostItem(
                component="funding",
                status=COST_STATUS_NOT_MODELED,
                value_bps=None,
                notes="no funding series attached to pair backtest",
            )
        )
        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                ResearchCostItem(component="slippage", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="spread", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                funding_item,
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes="dual-leg pair spread engine models assumed per-side turnover fee and optional funding",
        )

    if engine_id in ("gianluca_wave_expectancy/1", "swing_trend_breakout/1"):
        cost_cfg = dict(cfg.get("cost") or cfg)
        mult = _opt_nonneg_float(cost_cfg.get("cost_multiplier")) or 1.0
        entry_fee = (_opt_nonneg_float(cost_cfg.get("entry_fee_bps")) or 0.0) * mult
        tp_fee = (_opt_nonneg_float(cost_cfg.get("tp_fee_bps")) or 0.0) * mult
        sl_fee = (_opt_nonneg_float(cost_cfg.get("sl_fee_bps")) or 0.0) * mult
        slip_bps = (_opt_nonneg_float(cost_cfg.get("slippage_bps")) or 0.0) * mult
        max_fee = max(entry_fee, tp_fee, sl_fee)

        fee_item = ResearchCostItem(
            component="fee",
            status=COST_STATUS_ASSUMED if max_fee > 0 else COST_STATUS_NOT_MODELED,
            value_bps=entry_fee if max_fee > 0 else None,
            registry_ref="taker_fee_assumption" if max_fee > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if max_fee > 0 else None,
            notes=(
                f"maker/taker split (entry={entry_fee:.2f}bps, tp_maker={tp_fee:.2f}bps, "
                f"sl={sl_fee:.2f}bps, multiplier={mult:.2f}x); 1x and 2x stress reported"
                if max_fee > 0
                else "entry/tp/sl fees are 0"
            ),
        )
        slip_item = ResearchCostItem(
            component="slippage",
            status=COST_STATUS_ASSUMED if slip_bps > 0 else COST_STATUS_NOT_MODELED,
            value_bps=slip_bps if slip_bps > 0 else None,
            registry_ref="spread_assumption" if slip_bps > 0 else None,
            source_class=SOURCE_CONSERVATIVE_MODEL if slip_bps > 0 else None,
            notes=(
                f"per-side taker directional slippage={slip_bps:.2f}bps (strict-penetration maker TP=0bps at 1x, conservative stress at >1x)"
                if slip_bps > 0
                else "slippage_bps is 0"
            ),
        )
        funding_item = ResearchCostItem(
            component="funding",
            status=COST_STATUS_CALIBRATED,
            value_bps=None,
            registry_ref="funding_rate",
            source_class=SOURCE_MARKET_DATA,
            notes="timestamp-exact historical funding_rates (1h/2h/4h/8h mixed intervals via funding_semantics)",
        )
        return ResearchCostBinding(
            engine_id=engine_id,
            items=(
                fee_item,
                slip_item,
                ResearchCostItem(component="spread", status=COST_STATUS_NOT_MODELED),
                ResearchCostItem(component="market_impact", status=COST_STATUS_NOT_MODELED),
                funding_item,
                ResearchCostItem(component="borrowing", status=COST_STATUS_NOT_MODELED),
            ),
            notes=f"{engine_id} binds maker/taker fees, directional slippage, and timestamp-exact historical funding",
        )

    raise ValueError(f"UNSUPPORTED_RESEARCH_COST_ENGINE:{engine_id}")
