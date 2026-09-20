"""HG-01 economic-producer legality gate (fail-closed contract + validators).

SCOPE
-----
Defines **what a real economic lifecycle must prove before any producer may
form a ``DIRECTIONAL_TRADE_EDGE`` economic sample**, and mechanically rejects
everything else. It is deliberately NOT a producer:

* it never reads or writes a store, ledger, artifact or registry
* it never fabricates, defaults, estimates or zero-fills a missing economic
  component
* it confers no authority: ``available=True`` only means "the declared inputs
  satisfy the legality contract", never "evidence exists"

WHY THIS EXISTS
---------------
``alpha_validation == 0`` is the correct fail-closed state until a real
round-trip with complete, authoritative economics exists. This module makes
that state *explicit and testable* instead of implicit: every rejection carries
a precise reason code, and the runtime input audit reports exactly which
authoritative inputs are missing.

LEGAL PRODUCER (the frozen definition)
--------------------------------------

~~~text
real authoritative lifecycle
  + complete entry/exit legs
  + complete required economics (fee, funding, slippage)
  + legal identity binding (run / sequence / sample / dataset / hypothesis /
    execution model)
  + single provenance class
  + no synthetic / injected / zero-filled economics
  + fail-closed for any invalid lifecycle
~~~

If any conjunct fails, ``producer = NOT AVAILABLE``.

COST SOURCE TAXONOMY
--------------------
Presence of a number is not authority. Every required cost component must
declare where it came from:

~~~text
MEASURED_FILL_STORE        fee_usdt recorded on the runtime fill
MEASURED_VENUE_INCOME      realized venue funding payment
MEASURED_VENUE_EXECUTION   per-fill execution quality from the venue
CONSERVATIVE_MODEL         a DECLARED non-measured model (TCA / research cost)
UNKNOWN                    no source (never usable)
~~~

A ``CONSERVATIVE_MODEL`` component keeps its existing research / TCA role (HG-11
stays OPEN and is NOT decided here); it simply cannot back
*certification-grade measured* economic evidence, and the verdict says so.

BOUNDARIES (unchanged by this module)
-------------------------------------
HG-13 canonical identity (``net_bps`` stays basis points), HG-01 measurement
semantics (``window_returns`` stays a fractional return), HG-04 ``evidence_type``
semantics, 22 bps / n >= 50 / net > 0, ``measurement_source``, the section 10
binding, EvidencePackage canonical semantics, Qualification / Certification
authority, the Frozen Zone and the execution spine are all untouched.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.research_run import ResearchRun

PRODUCER_LEGALITY_VERSION = "economic-producer-legality-v1"

#: Required economic components of one complete lifecycle.
REQUIRED_COST_COMPONENTS = ("fee", "funding", "slippage")

#: Cost sources that count as MEASURED (authoritative) economics.
COST_SOURCES_MEASURED = (
    "MEASURED_FILL_STORE",
    "MEASURED_VENUE_INCOME",
    "MEASURED_VENUE_EXECUTION",
)
#: Declared non-measured cost models (research / TCA role; never measured).
COST_SOURCES_MODEL = ("CONSERVATIVE_MODEL",)
COST_SOURCE_UNKNOWN = "UNKNOWN"
COST_SOURCES_ALL = COST_SOURCES_MEASURED + COST_SOURCES_MODEL + (COST_SOURCE_UNKNOWN,)

#: Runtime fill-store columns that could carry a MEASURED cost component.
#:
#: HG12-D FINAL CLOSE reconciled this map with the columns that actually exist:
#: execution quality is persisted as ``arrival_slippage_bps`` (the HG12-C
#: arrival-BBO binding), NOT as a generic ``slippage_bps``; and realized funding
#: has NO column at all because it is an accounting-truth value supplied by the
#: venue income authority (``funding_usdt`` was never a real column). The empty
#: string therefore means "this component cannot come from the fill store".
FILL_STORE_COST_COLUMN = {
    "fee": "fee_usdt",
    "funding": "",
    "slippage": "arrival_slippage_bps",
}

#: Value columns read for the per-component value counts (component -> column).
_VALUE_COLUMN = dict(FILL_STORE_COST_COLUMN)

#: Provenance classes that may back certification-grade measured evidence.
AUTHORITATIVE_SAMPLE_PROVENANCE = "REAL_EXCHANGE_FILL"

# -- reason codes ----------------------------------------------------------

REASON_NO_INPUT_FILLS = "NO_INPUT_FILLS"
REASON_NO_COMPLETE_SAMPLE = "NO_COMPLETE_ECONOMIC_SAMPLE"
REASON_INSUFFICIENT_COMPLETE_SAMPLES = "INSUFFICIENT_COMPLETE_SAMPLES"
REASON_LIFECYCLE_UNCLOSED = "LIFECYCLE_UNCLOSED"
REASON_LIFECYCLE_PARTIAL_CLOSE = "LIFECYCLE_PARTIAL_CLOSE"
REASON_LIFECYCLE_INVALID = "LIFECYCLE_INVALID"
REASON_SAMPLE_FAILED = "SAMPLE_FAILED"
REASON_SAMPLE_BLOCKED = "SAMPLE_BLOCKED"
REASON_COST_SOURCE_UNKNOWN = "COST_SOURCE_UNKNOWN"
REASON_COST_SOURCE_NOT_MEASURED = "COST_SOURCE_NOT_MEASURED"
REASON_COST_SOURCE_MODEL_REF_MISSING = "COST_MODEL_REF_MISSING"
REASON_ECONOMICS_NON_FINITE = "ECONOMICS_NON_FINITE"
REASON_ECONOMICS_PRECISION_INVALID = "ECONOMICS_PRECISION_INVALID"
REASON_PROVENANCE_MIXED = "MIXED_SAMPLE_PROVENANCE"
REASON_PROVENANCE_NOT_AUTHORITATIVE = "SAMPLE_PROVENANCE_NOT_AUTHORITATIVE"
REASON_RUN_SEQUENCE_BINDING = "RUN_SEQUENCE_BINDING_INVALID"
REASON_SEQUENCE_BLOCKED = "SEQUENCE_BLOCKED"
REASON_IDENTITY_SAMPLE_MISMATCH = "SAMPLE_IDENTITY_MISMATCH"
REASON_DUPLICATE_SAMPLE = "DUPLICATE_ECONOMIC_SAMPLE_ID"
REASON_RESULT_NOT_DETERMINISTIC = "RESULT_NOT_DETERMINISTIC"


@dataclass(frozen=True)
class CostSourceDeclarations:
    """Declared origin of each required cost component (no defaults)."""

    fee: str = COST_SOURCE_UNKNOWN
    funding: str = COST_SOURCE_UNKNOWN
    slippage: str = COST_SOURCE_UNKNOWN
    model_ref: str = ""

    def as_payload(self) -> dict[str, str]:
        return {
            "fee": self.fee,
            "funding": self.funding,
            "slippage": self.slippage,
            "model_ref": self.model_ref,
        }

    def invalid_values(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in REQUIRED_COST_COMPONENTS
            if getattr(self, name) not in COST_SOURCES_ALL
        )

    def unknown(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in REQUIRED_COST_COMPONENTS
            if getattr(self, name) == COST_SOURCE_UNKNOWN
        )

    def not_measured(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in REQUIRED_COST_COMPONENTS
            if getattr(self, name) in COST_SOURCES_MODEL
        )


@dataclass(frozen=True)
class ProducerLegalityVerdict:
    """Fail-closed verdict for "may a producer form measured evidence?"."""

    available: bool
    blockers: tuple[str, ...] = field(default=())
    detail: tuple[str, ...] = field(default=())
    sample_states: dict[str, int] = field(default_factory=dict)
    complete_sample_ids: tuple[str, ...] = field(default=())
    net_bps_series: tuple[str, ...] = field(default=())
    version: str = PRODUCER_LEGALITY_VERSION

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "available": self.available,
            "blockers": list(self.blockers),
            "detail": list(self.detail),
            "sample_states": dict(self.sample_states),
            "complete_sample_ids": list(self.complete_sample_ids),
            "net_bps_series": list(self.net_bps_series),
        }


@dataclass(frozen=True)
class RuntimeInputAudit:
    """What the runtime fill store can and cannot supply (observed, not assumed)."""

    fill_count: int
    entry_fill_count: int
    exit_fill_count: int
    fills_missing_fee: int
    closed_leg_possible: bool
    cost_columns_present: tuple[str, ...]
    cost_columns_absent: tuple[str, ...]
    observed_cost_sources: CostSourceDeclarations
    blockers: tuple[str, ...]
    cost_components_without_column: tuple[str, ...] = ()
    cost_value_counts: dict[str, int] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return {
            "fill_count": self.fill_count,
            "entry_fill_count": self.entry_fill_count,
            "exit_fill_count": self.exit_fill_count,
            "fills_missing_fee": self.fills_missing_fee,
            "closed_leg_possible": self.closed_leg_possible,
            "cost_columns_present": list(self.cost_columns_present),
            "cost_columns_absent": list(self.cost_columns_absent),
            "cost_components_without_column": list(self.cost_components_without_column),
            "cost_value_counts": dict(self.cost_value_counts),
            "observed_cost_sources": self.observed_cost_sources.as_payload(),
            "blockers": list(self.blockers),
        }


def evaluate_producer_legality(
    *,
    run: ResearchRun | None,
    sequence: CanonicalSequence | None,
    cost_sources: CostSourceDeclarations | None = None,
    min_complete_samples: int = 1,
    expected_net_bps_series: Sequence[str] | None = None,
) -> ProducerLegalityVerdict:
    """Decide whether the declared inputs may form measured economic evidence.

    Pure: no store, ledger or filesystem access; the verdict is recomputable
    from the arguments alone. ``available`` is True only when *every* legality
    conjunct holds.
    """
    sources = cost_sources or CostSourceDeclarations()
    blockers: list[str] = []
    detail: list[str] = []
    states: dict[str, int] = {}
    complete_ids: list[str] = []
    series: list[str] = []

    for name in sources.invalid_values():
        blockers.append(REASON_COST_SOURCE_UNKNOWN)
        detail.append(f"{REASON_COST_SOURCE_UNKNOWN}:{name}:{getattr(sources, name)}")
    for name in sources.unknown():
        blockers.append(REASON_COST_SOURCE_UNKNOWN)
        detail.append(f"{REASON_COST_SOURCE_UNKNOWN}:{name}")
    for name in sources.not_measured():
        blockers.append(REASON_COST_SOURCE_NOT_MEASURED)
        detail.append(f"{REASON_COST_SOURCE_NOT_MEASURED}:{name}")
    if sources.not_measured() and not str(sources.model_ref).strip():
        blockers.append(REASON_COST_SOURCE_MODEL_REF_MISSING)

    if run is None or sequence is None:
        return _verdict(
            blockers + [REASON_NO_INPUT_FILLS], detail, states, complete_ids, series
        )

    from sigforge.application.research_run_store import verify_run_binding

    ok, reasons = verify_run_binding(run, sequence)
    if not ok:
        blockers.append(REASON_RUN_SEQUENCE_BINDING)
        detail.extend(f"{REASON_RUN_SEQUENCE_BINDING}:{reason}" for reason in reasons)
    if sequence.blocked:
        blockers.append(REASON_SEQUENCE_BLOCKED)
        detail.extend(f"{REASON_SEQUENCE_BLOCKED}:{reason}" for reason in sequence.block_reasons)

    samples = tuple(sequence.samples)
    for sample in samples:
        states[sample.state] = states.get(sample.state, 0) + 1
    seen_ids: set[str] = set()
    for sample in samples:
        sample_id = sample.economic_sample_id
        if sample_id in seen_ids:
            blockers.append(REASON_DUPLICATE_SAMPLE)
            detail.append(f"{REASON_DUPLICATE_SAMPLE}:{sample_id}")
        seen_ids.add(sample_id)
        if sample.state == "COMPLETE":
            complete_ids.append(sample_id)
        elif sample.state == "EXCLUDE":
            reason = sample.reason_code
            blockers.append(
                REASON_LIFECYCLE_UNCLOSED
                if reason == "UNCLOSED_LIFECYCLE"
                else REASON_LIFECYCLE_PARTIAL_CLOSE
            )
            detail.append(f"{sample.state}:{reason}")
        elif sample.state == "INVALID":
            blockers.append(REASON_LIFECYCLE_INVALID)
            detail.append(f"{sample.state}:{sample.reason_code}")
        elif sample.state == "FAIL":
            blockers.append(REASON_SAMPLE_FAILED)
            detail.append(f"{sample.state}:{sample.reason_code}")
        else:
            blockers.append(REASON_SAMPLE_BLOCKED)
            detail.append(f"{sample.state}:{sample.reason_code}")

    run_id = run.research_run_id
    dataset_fp = run.dataset_identity.dataset_identity_fingerprint
    hypothesis_fp = run.hypothesis_identity.mapping_fingerprint
    for sample in samples:
        if (
            sample.research_unit_ref != run.research_unit_ref
            or sample.lock_sha256 != run.lock_sha256
            or sample.economic_unit_version != run.economic_unit_version
            or sample.dataset_identity_fingerprint != dataset_fp
            or sample.hypothesis_identity_fingerprint != hypothesis_fp
            or sequence.research_run_id != run_id
        ):
            blockers.append(REASON_IDENTITY_SAMPLE_MISMATCH)
            detail.append(f"{REASON_IDENTITY_SAMPLE_MISMATCH}:{sample.economic_sample_id}")

    provenances = {sample.provenance for sample in samples}
    if len(provenances) > 1:
        blockers.append(REASON_PROVENANCE_MIXED)
        detail.append(f"{REASON_PROVENANCE_MIXED}:{sorted(provenances)}")
    for sample in samples:
        if sample.state == "COMPLETE" and sample.provenance != AUTHORITATIVE_SAMPLE_PROVENANCE:
            blockers.append(REASON_PROVENANCE_NOT_AUTHORITATIVE)
            detail.append(
                f"{REASON_PROVENANCE_NOT_AUTHORITATIVE}:{sample.economic_sample_id}"
                f":{sample.provenance}"
            )

    for sample in samples:
        if sample.state != "COMPLETE":
            continue
        if sample.net_bps is None:
            blockers.append(REASON_ECONOMICS_NON_FINITE)
            detail.append(f"{REASON_ECONOMICS_NON_FINITE}:{sample.economic_sample_id}")
            continue
        if not Decimal(sample.net_bps).is_finite():
            blockers.append(REASON_ECONOMICS_NON_FINITE)
            detail.append(f"{REASON_ECONOMICS_NON_FINITE}:{sample.economic_sample_id}")
            continue
        try:
            series.append(_canonical_bps(sample))
        except Exception:  # noqa: BLE001 - canonicalization failure is a blocker
            blockers.append(REASON_ECONOMICS_PRECISION_INVALID)
            detail.append(f"{REASON_ECONOMICS_PRECISION_INVALID}:{sample.economic_sample_id}")

    if not samples:
        blockers.append(REASON_NO_INPUT_FILLS)
    if not complete_ids:
        blockers.append(REASON_NO_COMPLETE_SAMPLE)
    elif len(complete_ids) < max(1, int(min_complete_samples)):
        blockers.append(REASON_INSUFFICIENT_COMPLETE_SAMPLES)
        detail.append(f"{REASON_INSUFFICIENT_COMPLETE_SAMPLES}:{len(complete_ids)}")

    ordered = tuple(sorted(series))
    if expected_net_bps_series is not None:
        if tuple(expected_net_bps_series) != ordered:
            blockers.append(REASON_RESULT_NOT_DETERMINISTIC)
            detail.append(REASON_RESULT_NOT_DETERMINISTIC)

    return _verdict(blockers, detail, states, complete_ids, ordered)


def audit_runtime_fill_store(
    fills: Iterable[Any],
    *,
    fill_store_columns: Iterable[str],
) -> RuntimeInputAudit:
    """Describe what the runtime fill store actually supplies (no writes).

    ``fills`` are already-read runtime rows (mappings or objects with ``side`` /
    ``fee_usdt``) and ``fill_store_columns`` is the observed table schema, so
    the audit never assumes a capability: the cost source map is derived from
    the columns that really exist.
    """
    rows = tuple(fills)
    entries = [row for row in rows if _side_of(row) == "buy"]
    exits = [row for row in rows if _side_of(row) == "sell"]
    missing_fee = sum(1 for row in rows if _fee_of(row) is None)

    columns = {str(name) for name in fill_store_columns}
    present: list[str] = []
    absent: list[str] = []
    without_column: list[str] = []
    sources: dict[str, str] = {}
    value_counts: dict[str, int] = {}
    for component in REQUIRED_COST_COMPONENTS:
        column = FILL_STORE_COST_COLUMN[component]
        if not column:
            # no runtime column exists: a column check can never claim the value
            without_column.append(component)
            value_counts[component] = 0
            sources[component] = COST_SOURCE_UNKNOWN
            continue
        if column in columns:
            present.append(column)
        else:
            absent.append(column)
        counts = sum(
            1 for row in rows if _component_value_of(row, column) not in (None, "")
        )
        value_counts[component] = counts
        # A column existing is the *only* way a MEASURED source can exist today;
        # the source is only claimed when at least one row really carries a value
        # (a column that exists but is NULL everywhere is still UNKNOWN).
        sources[component] = (
            _measured_source_for(component)
            if column in columns and counts
            else COST_SOURCE_UNKNOWN
        )

    blockers: list[str] = []
    if not rows:
        blockers.append(REASON_NO_INPUT_FILLS)
    closed_leg_possible = bool(entries) and bool(exits)
    if not closed_leg_possible:
        blockers.append(REASON_LIFECYCLE_UNCLOSED)
    if missing_fee:
        blockers.append(REASON_SAMPLE_FAILED)
    for component, source in sources.items():
        if source == COST_SOURCE_UNKNOWN:
            blockers.append(REASON_COST_SOURCE_UNKNOWN)

    return RuntimeInputAudit(
        fill_count=len(rows),
        entry_fill_count=len(entries),
        exit_fill_count=len(exits),
        fills_missing_fee=missing_fee,
        closed_leg_possible=closed_leg_possible,
        cost_columns_present=tuple(present),
        cost_columns_absent=tuple(absent),
        observed_cost_sources=CostSourceDeclarations(**sources),
        blockers=tuple(dict.fromkeys(blockers)),
        cost_components_without_column=tuple(without_column),
        cost_value_counts=value_counts,
    )


def _measured_source_for(component: str) -> str:
    if component == "fee":
        return "MEASURED_FILL_STORE"
    if component == "funding":
        return "MEASURED_VENUE_INCOME"
    return "MEASURED_VENUE_EXECUTION"


def _canonical_bps(sample: EconomicSample) -> str:
    from sigforge.contracts.canonical_serialization import canonical_decimal

    return canonical_decimal(sample.net_bps, field="net_bps")


def _verdict(
    blockers: list[str],
    detail: list[str],
    states: dict[str, int],
    complete_ids: list[str],
    series: list[str],
) -> ProducerLegalityVerdict:
    unique = tuple(dict.fromkeys(blockers))
    return ProducerLegalityVerdict(
        available=not unique,
        blockers=unique,
        detail=tuple(detail),
        sample_states=dict(states),
        complete_sample_ids=tuple(sorted(complete_ids)),
        net_bps_series=tuple(series),
    )


def _side_of(row: Any) -> str:
    if isinstance(row, Mapping):
        return str(row.get("side") or "").lower()
    return str(getattr(row, "side", "") or "").lower()


def _fee_of(row: Any) -> Any:
    if isinstance(row, Mapping):
        return row.get("fee_usdt")
    return getattr(row, "fee_usdt", None)


def _component_value_of(row: Any, column: str) -> Any:
    """Read one cost column from a runtime row (mapping or object)."""
    if isinstance(row, Mapping):
        return row.get(column)
    return getattr(row, column, None)
