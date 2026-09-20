"""HG12-D FINAL CLOSE - economic lifecycle consumption bridge.

The HG12-C runtime seam WRITES execution truth and arrival-BBO provenance into
``execution_fills``. This module is the consumer: it turns already-persisted
runtime truth into a *consumable* lifecycle without inventing anything.

~~~text
execution_fills (HG12-C provenance columns)
        -> RealFill                      (economic_lifecycle)
        -> DeclaredLifecycle             (multi-fill / add-position, declared)
        -> FeeTruth + LegSlippage + FundingTruth
        -> HG-13 EconomicSample          (only when HG-13 itself says COMPLETE)
        -> HG-11 cost eligibility + measured-cost readiness verdict
~~~

It introduces no threshold, no formula and no authority: the HG-13 identity and
net-bps arithmetic are reused unchanged, and the HG-11 cost semantics, benchmark
formula and funding accounting are reused unchanged. Nothing here writes a
store, ledger, artifact, evidence object, Qualification, Certification or
Candidate, and nothing here touches the execution plane.

FAIL-CLOSED RULES (each one is covered by an adversarial test)
-------------------------------------------------------------
* a NULL/absent value is never coerced to zero: "missing fee" is UNKNOWN while
  an *explicit venue zero* (``fee_usdt == 0``) stays a valid 0;
* a fee value is only accepted when its ``fee_source`` provenance corroborates
  it - a value whose source is missing, and a ``fee_source`` claim without a
  value, are INCOHERENT and can never back a measured cost;
* a stored arrival-BBO slippage is only consumed together with its observation
  id AND arrival timestamp, keeps the HG-11 directional sign (positive =
  adverse), and is re-derived from the observation when a store is supplied - a
  mismatch or an unreadable observation is UNKNOWN, never "close enough";
* realized funding comes only from the HG-11 accounting-truth attribution. A
  market-data funding rate, a fixture, or a missing coverage window can never
  stand in for it, and "no event" is only ZERO when the authority covers the
  whole window;
* an unclosed lifecycle never gets a synthetic exit: it is NOT_ELIGIBLE with
  reason UNCLOSED_LIFECYCLE and no sample;
* account scope has no venue-authoritative binding today, so the certification
  track stays BLOCKED (the measurement sample, when HG-13 produces COMPLETE, is
  never evidence and never enters Qualification / Certification).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sigforge.application.benchmark_truth import (
    LEG_ENTRY,
    LEG_EXIT,
    SlippageResult,
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    arrival_benchmark_side,
    lifecycle_execution_slippage,
)
from sigforge.application.bbo_live_collector import (
    MAX_STALENESS_MS,
    VENUE as BBO_LIVE_VENUE,
    bind_fill_arrival_by_receive_time,
)
from sigforge.application.bbo_truth import ArrivalBboStore, FillArrivalBinding
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    RealFill,
    RUNTIME_FILL_PAIRING_RULE,
    SampleBinding,
    build_sample_from_fills,
)
from sigforge.application.funding_truth import (
    FundingAttribution,
    RealizedFundingEvent,
    RealizedFundingSource,
    STATUS_ATTRIBUTED as FUNDING_ATTRIBUTED,
    STATUS_ZERO_ASSERTED as FUNDING_ZERO_ASSERTED,
    STATUS_UNKNOWN as FUNDING_UNKNOWN,
    attribute_lifecycle_funding,
    funding_cost_usdt,
)
from sigforge.application.measured_cost_readiness import (
    MeasuredReadinessVerdict,
    evaluate_measured_cost_readiness,
)
from sigforge.application.sample_cost_eligibility import (
    STATUS_ELIGIBLE,
    STATUS_UNKNOWN as ELIGIBILITY_UNKNOWN,
    SampleCostEligibility,
    evaluate_sample_cost_eligibility,
    slippage_bps_to_usdt,
)
from sigforge.contracts.economic_sample import EconomicSample

CONSUMPTION_VERSION = "hg12d-lifecycle-consumption-v1"

# -- fee provenance states --------------------------------------------------

FEE_STATE_MEASURED = "MEASURED"
FEE_STATE_EXPLICIT_ZERO = "EXPLICIT_ZERO"
FEE_STATE_UNKNOWN = "UNKNOWN"
FEE_STATE_INCOHERENT = "INCOHERENT_PROVENANCE"

FEE_SOURCE_EXECUTION_TRUTH = "EXECUTION_TRUTH"

# -- verdict states ---------------------------------------------------------

STATUS_NOT_ELIGIBLE = "NOT_ELIGIBLE"

CERTIFICATION_TRACK_READY = "READY"
CERTIFICATION_TRACK_BLOCKED = "BLOCKED"

ACCOUNT_SCOPE_PROVEN = "PROVEN"
ACCOUNT_SCOPE_UNPROVEN = "UNPROVEN"

#: The runtime fill store declares ``fee_usdt``, but the VENUE fee currency and
#: any base-asset->USDT conversion rate are not persisted, so a consumption
#: boundary can never re-verify that a stored fee really is USDT.
FEE_UNIT_DECLARED = "DECLARED_USDT_BY_RUNTIME_STORE"
FEE_UNIT_VENUE_VERIFIED = "VENUE_VERIFIED"

# -- reason codes -----------------------------------------------------------

REASON_FEE_UNKNOWN = "FEE_UNKNOWN"
REASON_FEE_SOURCE_MISSING = "FEE_SOURCE_MISSING"
REASON_FEE_SOURCE_WITHOUT_VALUE = "FEE_SOURCE_WITHOUT_VALUE"
REASON_FEE_SOURCE_UNRECOGNISED = "FEE_SOURCE_UNRECOGNISED"
REASON_FEE_LEG_UNKNOWN = "FEE_LEG_UNKNOWN"

REASON_SLIPPAGE_NOT_MEASURED = "SLIPPAGE_NOT_MEASURED"
REASON_SLIPPAGE_OBSERVATION_UNREADABLE = "SLIPPAGE_OBSERVATION_UNREADABLE"
REASON_SLIPPAGE_STORED_VALUE_MISMATCH = "SLIPPAGE_STORED_VALUE_MISMATCH"
REASON_SLIPPAGE_LEG_INCOMPLETE = "SLIPPAGE_LEG_INCOMPLETE"

REASON_LIFECYCLE_EMPTY_ENTRY = "LIFECYCLE_EMPTY_ENTRY"
REASON_LIFECYCLE_UNKNOWN_FILL = "LIFECYCLE_UNKNOWN_FILL"
REASON_LIFECYCLE_DUPLICATE_FILL = "LIFECYCLE_DUPLICATE_FILL"
REASON_LIFECYCLE_OVERLAPPING_LEG = "LIFECYCLE_OVERLAPPING_LEG"
REASON_LIFECYCLE_MIXED_SYMBOL = "LIFECYCLE_MIXED_SYMBOL"
REASON_LIFECYCLE_MIXED_DIRECTION = "LIFECYCLE_MIXED_DIRECTION"
REASON_LIFECYCLE_QTY_MISMATCH = "LIFECYCLE_QTY_MISMATCH"
REASON_LIFECYCLE_CHRONOLOGY = "LIFECYCLE_CHRONOLOGY_INVALID"

REASON_ACCOUNT_SCOPE_UNPROVEN = "ACCOUNT_SCOPE_UNPROVEN"
REASON_FEE_UNIT_UNVERIFIED = "FEE_UNIT_NOT_VENUE_VERIFIED"


class LifecycleDeclarationError(ValueError):
    """The declared legs cannot name a lifecycle (caller input error)."""


# ---------------------------------------------------------------------------
# fee truth
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FeeTruth:
    """One fill's measured fee, or why it cannot be used as a measured fee."""

    fill_id: str
    state: str
    fee_usdt: Decimal | None = None
    fee_source: str = ""
    reasons: tuple[str, ...] = ()
    version: str = CONSUMPTION_VERSION

    @property
    def usable(self) -> bool:
        return self.state in (FEE_STATE_MEASURED, FEE_STATE_EXPLICIT_ZERO)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "fill_id": self.fill_id,
            "state": self.state,
            "fee_usdt": None if self.fee_usdt is None else str(self.fee_usdt),
            "fee_source": self.fee_source,
            "reasons": list(self.reasons),
        }


def classify_fee(fill: RealFill) -> FeeTruth:
    """Classify one fill's fee value against its declared provenance.

    ``fee_usdt == 0`` with a corroborating source is a *valid* zero; a missing
    value never becomes zero; a value and a source that disagree are INCOHERENT.
    """
    source = str(fill.fee_source or "").strip().upper()
    value = fill.fee_usdt

    if value is None:
        if source == FEE_SOURCE_EXECUTION_TRUTH:
            # the writer claimed venue truth but persisted no value
            return FeeTruth(
                fill_id=fill.fill_id,
                state=FEE_STATE_INCOHERENT,
                fee_source=source,
                reasons=(REASON_FEE_SOURCE_WITHOUT_VALUE,),
            )
        return FeeTruth(
            fill_id=fill.fill_id,
            state=FEE_STATE_UNKNOWN,
            fee_source=source,
            reasons=(REASON_FEE_UNKNOWN,),
        )

    if not isinstance(value, Decimal) or not value.is_finite():
        return FeeTruth(
            fill_id=fill.fill_id,
            state=FEE_STATE_UNKNOWN,
            fee_source=source,
            reasons=(REASON_FEE_UNKNOWN,),
        )

    if source != FEE_SOURCE_EXECUTION_TRUTH:
        # a fee value without a corroborating provenance can never be measured
        reason = (
            REASON_FEE_SOURCE_MISSING
            if not source
            else REASON_FEE_SOURCE_UNRECOGNISED
        )
        return FeeTruth(
            fill_id=fill.fill_id,
            state=FEE_STATE_INCOHERENT,
            fee_usdt=value,
            fee_source=source,
            reasons=(reason,),
        )

    if value == 0:
        return FeeTruth(
            fill_id=fill.fill_id,
            state=FEE_STATE_EXPLICIT_ZERO,
            fee_usdt=Decimal("0"),
            fee_source=source,
        )
    return FeeTruth(
        fill_id=fill.fill_id,
        state=FEE_STATE_MEASURED,
        fee_usdt=value,
        fee_source=source,
    )


@dataclass(frozen=True)
class LegFeeCost:
    """One leg's aggregated measured fee (all constituent fills must be usable)."""

    leg_role: str
    state: str
    fee_usdt: Decimal | None = None
    fill_ids: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()

    @property
    def usable(self) -> bool:
        return self.state in (FEE_STATE_MEASURED, FEE_STATE_EXPLICIT_ZERO)

    def to_payload(self) -> dict[str, Any]:
        return {
            "leg_role": self.leg_role,
            "state": self.state,
            "fee_usdt": None if self.fee_usdt is None else str(self.fee_usdt),
            "fill_ids": list(self.fill_ids),
            "reasons": list(self.reasons),
        }


def leg_fee_cost(fills: Sequence[RealFill], *, leg_role: str) -> LegFeeCost:
    """Sum one leg's fees; any unusable member makes the whole leg UNKNOWN."""
    truths = tuple(classify_fee(fill) for fill in fills)
    fill_ids = tuple(fill.fill_id for fill in fills)
    if not fills:
        return LegFeeCost(
            leg_role=leg_role,
            state=FEE_STATE_UNKNOWN,
            fill_ids=fill_ids,
            reasons=(REASON_FEE_LEG_UNKNOWN,),
        )
    reasons: list[str] = []
    for truth in truths:
        if not truth.usable:
            reasons.append(f"{truth.state}:{truth.fill_id}")
    if reasons:
        return LegFeeCost(
            leg_role=leg_role,
            state=FEE_STATE_UNKNOWN,
            fill_ids=fill_ids,
            reasons=tuple(reasons),
        )
    total = sum((truth.fee_usdt for truth in truths), Decimal("0"))
    state = (
        FEE_STATE_EXPLICIT_ZERO
        if total == 0
        else FEE_STATE_MEASURED
    )
    return LegFeeCost(
        leg_role=leg_role,
        state=state,
        fee_usdt=total,
        fill_ids=fill_ids,
    )


# ---------------------------------------------------------------------------
# declared lifecycle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeclaredLifecycle:
    """A lifecycle named by its fill legs (never inferred from position_id)."""

    grouping_rule_ref: str
    symbol: str
    position_side: str
    entry_fill_ids: tuple[str, ...]
    exit_fill_ids: tuple[str, ...] = ()
    entry_qty: Decimal = Decimal("0")
    exit_qty: Decimal | None = None
    reasons: tuple[str, ...] = ()
    version: str = CONSUMPTION_VERSION

    @property
    def unclosed(self) -> bool:
        return not self.exit_fill_ids

    @property
    def complete(self) -> bool:
        return bool(self.exit_fill_ids) and not self.reasons

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "grouping_rule_ref": self.grouping_rule_ref,
            "symbol": self.symbol,
            "position_side": self.position_side,
            "entry_fill_ids": list(self.entry_fill_ids),
            "exit_fill_ids": list(self.exit_fill_ids),
            "entry_qty": str(self.entry_qty),
            "exit_qty": None if self.exit_qty is None else str(self.exit_qty),
            "unclosed": self.unclosed,
            "complete": self.complete,
            "reasons": list(self.reasons),
        }


def declare_lifecycle(
    *,
    fills: Sequence[RealFill],
    entry_fill_ids: Sequence[str],
    exit_fill_ids: Sequence[str] = (),
    grouping_rule_ref: str = RUNTIME_FILL_PAIRING_RULE,
) -> DeclaredLifecycle:
    """Declare one lifecycle explicitly (multi-fill and add-position capable).

    Structurally impossible declarations raise ``LifecycleDeclarationError``
    (unknown / duplicated / overlapping fill ids, empty entry leg). Data-level
    disagreement (symbol, direction, quantity, chronology) is reported in
    ``reasons`` so the consumer can fail closed instead of raising.
    """
    by_id = {fill.fill_id: fill for fill in fills}
    entry_ids = tuple(str(fid) for fid in entry_fill_ids)
    exit_ids = tuple(str(fid) for fid in exit_fill_ids)

    if not entry_ids:
        raise LifecycleDeclarationError(REASON_LIFECYCLE_EMPTY_ENTRY)
    for fid in entry_ids + exit_ids:
        if fid not in by_id:
            raise LifecycleDeclarationError(f"{REASON_LIFECYCLE_UNKNOWN_FILL}:{fid}")
    if len(set(entry_ids)) != len(entry_ids) or len(set(exit_ids)) != len(exit_ids):
        raise LifecycleDeclarationError(REASON_LIFECYCLE_DUPLICATE_FILL)
    if set(entry_ids).intersection(exit_ids):
        raise LifecycleDeclarationError(REASON_LIFECYCLE_OVERLAPPING_LEG)

    entry_fills = [by_id[fid] for fid in entry_ids]
    exit_fills = [by_id[fid] for fid in exit_ids]
    symbol = entry_fills[0].symbol
    position_side = "long" if entry_fills[0].side == "buy" else "short"
    entry_qty = sum((fill.amount for fill in entry_fills), Decimal("0"))
    exit_qty = (
        sum((fill.amount for fill in exit_fills), Decimal("0")) if exit_fills else None
    )

    reasons: list[str] = []
    if any(fill.symbol != symbol for fill in entry_fills + exit_fills):
        reasons.append(REASON_LIFECYCLE_MIXED_SYMBOL)
    expected_entry_side = "buy" if position_side == "long" else "sell"
    expected_exit_side = "sell" if position_side == "long" else "buy"
    if any(fill.side != expected_entry_side for fill in entry_fills):
        reasons.append(REASON_LIFECYCLE_MIXED_DIRECTION)
    if any(fill.side != expected_exit_side for fill in exit_fills):
        reasons.append(REASON_LIFECYCLE_MIXED_DIRECTION)
    if exit_qty is not None and exit_qty != entry_qty:
        reasons.append(REASON_LIFECYCLE_QTY_MISMATCH)
    if exit_fills:
        entry_ts = max(fill.filled_at for fill in entry_fills)
        exit_ts = min(fill.filled_at for fill in exit_fills)
        if exit_ts < entry_ts:
            reasons.append(REASON_LIFECYCLE_CHRONOLOGY)

    return DeclaredLifecycle(
        grouping_rule_ref=grouping_rule_ref,
        symbol=symbol,
        position_side=position_side,
        entry_fill_ids=entry_ids,
        exit_fill_ids=exit_ids,
        entry_qty=entry_qty,
        exit_qty=exit_qty,
        reasons=tuple(dict.fromkeys(reasons)),
    )


# ---------------------------------------------------------------------------
# arrival-BBO slippage consumption
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LegSlippage:
    """One leg's consumed arrival-BBO slippage (HG-11 result, measured or not)."""

    leg_role: str
    fill_ids: tuple[str, ...]
    result: SlippageResult
    version: str = CONSUMPTION_VERSION

    @property
    def attributed(self) -> bool:
        return self.result.attributed

    @property
    def slippage_bps(self) -> Decimal | None:
        return self.result.slippage_bps

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "leg_role": self.leg_role,
            "fill_ids": list(self.fill_ids),
            "result": self.result.to_payload(),
        }


def consume_leg_slippage(
    fills: Sequence[RealFill],
    *,
    leg_role: str,
    position_side: str,
    venue: str = BBO_LIVE_VENUE,
    store: ArrivalBboStore | None = None,
    max_staleness_ms: int = MAX_STALENESS_MS,
) -> LegSlippage:
    """Consume the arrival-BBO slippage a leg's fills already carry.

    ``store=None`` consumes the persisted triple (observation id + arrival
    timestamp + measured bps) that the HG12-C seam produced with the HG-11
    formula. Passing a store re-derives the value from the observation and fails
    closed on any mismatch, unreadable observation or non-market-data source.
    """
    fill_ids = tuple(fill.fill_id for fill in fills)
    role = str(leg_role).upper()
    if role not in (LEG_ENTRY, LEG_EXIT):
        return LegSlippage(
            leg_role=role,
            fill_ids=fill_ids,
            result=SlippageResult(
                status=STATUS_UNKNOWN, reasons=(REASON_SLIPPAGE_LEG_INCOMPLETE,)
            ),
        )
    if not fills:
        return LegSlippage(
            leg_role=role,
            fill_ids=fill_ids,
            result=SlippageResult(
                status=STATUS_UNKNOWN, reasons=(REASON_SLIPPAGE_LEG_INCOMPLETE,)
            ),
        )

    aggregate: Decimal | None = Decimal("0")
    observation_ids: list[str] = []
    for fill in fills:
        leg = _fill_slippage(
            fill,
            leg_role=role,
            position_side=position_side,
            venue=venue,
            store=store,
            max_staleness_ms=max_staleness_ms,
        )
        if not leg.attributed:
            return LegSlippage(leg_role=role, fill_ids=fill_ids, result=leg)
        observation_ids.append(leg.observation_id)
        aggregate = aggregate + leg.slippage_bps  # type: ignore[operator]

    return LegSlippage(
        leg_role=role,
        fill_ids=fill_ids,
        result=SlippageResult(
            status=STATUS_ATTRIBUTED,
            slippage_bps=aggregate,
            benchmark_side=arrival_benchmark_side(
                side=position_side, leg_role=role
            )
            or "",
            observation_id=observation_ids[0] if len(observation_ids) == 1 else "",
            benchmark_received_at=(
                str(fills[0].arrival_bbo_received_at) if len(fills) == 1 else ""
            ),
        ),
    )


def _fill_slippage(
    fill: RealFill,
    *,
    leg_role: str,
    position_side: str,
    venue: str,
    store: ArrivalBboStore | None,
    max_staleness_ms: int,
) -> SlippageResult:
    observation_id = str(fill.arrival_bbo_observation_id or "")
    received_at = str(fill.arrival_bbo_received_at or "")
    stored_bps = fill.arrival_slippage_bps
    if not observation_id or not received_at or stored_bps is None:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            observation_id=observation_id,
            benchmark_received_at=received_at,
            reasons=(REASON_SLIPPAGE_NOT_MEASURED,),
        )
    if not isinstance(stored_bps, Decimal) or not stored_bps.is_finite():
        return SlippageResult(
            status=STATUS_UNKNOWN,
            observation_id=observation_id,
            benchmark_received_at=received_at,
            reasons=(REASON_SLIPPAGE_NOT_MEASURED,),
        )
    if store is None:
        return SlippageResult(
            status=STATUS_ATTRIBUTED,
            slippage_bps=stored_bps,
            benchmark_side=(
                arrival_benchmark_side(side=position_side, leg_role=leg_role) or ""
            ),
            observation_id=observation_id,
            benchmark_received_at=received_at,
        )

    rederived = bind_fill_arrival_by_receive_time(
        store,
        fill_id=fill.fill_id,
        symbol=fill.symbol,
        venue=venue,
        side=position_side,
        leg_role=leg_role,
        fill_time_utc=received_at,
        fill_price=fill.price,
        max_staleness_ms=max_staleness_ms,
    )
    if not rederived.attributed:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            observation_id=observation_id,
            benchmark_received_at=received_at,
            reasons=(REASON_SLIPPAGE_OBSERVATION_UNREADABLE, *rederived.reasons),
        )
    if rederived.observation_id != observation_id or (
        rederived.slippage_bps != stored_bps
    ):
        return SlippageResult(
            status=STATUS_UNKNOWN,
            observation_id=observation_id,
            benchmark_received_at=received_at,
            reasons=(REASON_SLIPPAGE_STORED_VALUE_MISMATCH,),
        )
    return rederived


@dataclass(frozen=True)
class LifecycleSlippage:
    """Both legs' consumed slippage plus the HG-11 lifecycle sum."""

    entry: LegSlippage
    exit: LegSlippage | None
    total_bps: Decimal | None = None
    reasons: tuple[str, ...] = ()
    version: str = CONSUMPTION_VERSION

    @property
    def complete(self) -> bool:
        return self.total_bps is not None

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "entry": self.entry.to_payload(),
            "exit": None if self.exit is None else self.exit.to_payload(),
            "total_bps": None if self.total_bps is None else str(self.total_bps),
            "reasons": list(self.reasons),
        }


def consume_lifecycle_slippage(
    declared: DeclaredLifecycle,
    fills: Sequence[RealFill],
    *,
    venue: str = BBO_LIVE_VENUE,
    store: ArrivalBboStore | None = None,
    max_staleness_ms: int = MAX_STALENESS_MS,
) -> LifecycleSlippage:
    """Consume both legs; an unclosed lifecycle stays incomplete (never zero)."""
    by_id = {fill.fill_id: fill for fill in fills}
    entry_fills = [by_id[fid] for fid in declared.entry_fill_ids]
    exit_fills = [by_id[fid] for fid in declared.exit_fill_ids]
    entry = consume_leg_slippage(
        entry_fills,
        leg_role=LEG_ENTRY,
        position_side=declared.position_side,
        venue=venue,
        store=store,
        max_staleness_ms=max_staleness_ms,
    )
    if not exit_fills:
        return LifecycleSlippage(
            entry=entry,
            exit=None,
            total_bps=None,
            reasons=(REASON_SLIPPAGE_LEG_INCOMPLETE,),
        )
    exit_leg = consume_leg_slippage(
        exit_fills,
        leg_role=LEG_EXIT,
        position_side=declared.position_side,
        venue=venue,
        store=store,
        max_staleness_ms=max_staleness_ms,
    )
    total = lifecycle_execution_slippage(entry.result, exit_leg.result)
    reasons: tuple[str, ...] = ()
    if total is None:
        reasons = (REASON_SLIPPAGE_LEG_INCOMPLETE,)
        reasons += tuple(entry.result.reasons) + tuple(exit_leg.result.reasons)
    return LifecycleSlippage(
        entry=entry,
        exit=exit_leg,
        total_bps=total,
        reasons=tuple(dict.fromkeys(reasons)),
    )


# ---------------------------------------------------------------------------
# funding consumption
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FundingTruth:
    """One lifecycle's realized-funding consumption result (HG-11 semantics)."""

    status: str
    amount_usdt: Decimal | None = None
    attribution: FundingAttribution | None = None
    version: str = CONSUMPTION_VERSION

    @property
    def authoritative(self) -> bool:
        return self.status in (FUNDING_ATTRIBUTED, FUNDING_ZERO_ASSERTED)

    @property
    def explicit_zero(self) -> bool:
        return self.status == FUNDING_ZERO_ASSERTED

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "amount_usdt": None if self.amount_usdt is None else str(self.amount_usdt),
            "attribution": (
                None if self.attribution is None else self.attribution.to_payload()
            ),
        }


def consume_funding(
    *,
    symbol: str,
    entry_ts_utc: str,
    exit_ts_utc: str,
    source: RealizedFundingSource | None = None,
    events: Iterable[RealizedFundingEvent] = (),
    venue: str = BBO_LIVE_VENUE,
) -> FundingTruth:
    """Consume realized funding through the HG-11 accounting-truth contract."""
    attribution = attribute_lifecycle_funding(
        symbol=symbol,
        venue=venue,
        entry_ts_utc=entry_ts_utc,
        exit_ts_utc=exit_ts_utc,
        source=source,
        events=tuple(events),
    )
    return FundingTruth(
        status=attribution.status,
        amount_usdt=funding_cost_usdt(attribution),
        attribution=attribution,
    )


def funding_unknown() -> FundingTruth:
    """The honest answer while no authoritative venue income source exists."""
    return FundingTruth(status=FUNDING_UNKNOWN)


# ---------------------------------------------------------------------------
# account scope
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AccountScope:
    """Declared account-scope authority (no invention, no fingerprint)."""

    status: str = ACCOUNT_SCOPE_UNPROVEN
    authority: str = ""
    reasons: tuple[str, ...] = (REASON_ACCOUNT_SCOPE_UNPROVEN,)
    version: str = CONSUMPTION_VERSION

    @property
    def proven(self) -> bool:
        return self.status == ACCOUNT_SCOPE_PROVEN

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "authority": self.authority,
            "reasons": list(self.reasons),
        }


def account_scope_declaration() -> AccountScope:
    """Today's only defensible declaration: no venue-authoritative binding."""
    return AccountScope()


def fee_unit_provenance() -> str:
    """How well the consumed fee's unit is established (never overstated).

    The fill store names the column ``fee_usdt``, so USDT is the *declared*
    contract; the venue currency and any conversion rate are not persisted, so
    the unit cannot be re-verified from the store alone.
    """
    return FEE_UNIT_DECLARED


# ---------------------------------------------------------------------------
# the producer boundary
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LifecycleConsumption:
    """Result of consuming one declared lifecycle (fail-closed, no writes)."""

    lifecycle: DeclaredLifecycle
    status: str
    sample: EconomicSample | None = None
    sample_state: str = ""
    sample_reason_code: str = ""
    entry_fee: LegFeeCost | None = None
    exit_fee: LegFeeCost | None = None
    slippage: LifecycleSlippage | None = None
    funding: FundingTruth | None = None
    account_scope: AccountScope = field(default_factory=account_scope_declaration)
    fee_unit: str = FEE_UNIT_DECLARED
    eligibility: SampleCostEligibility | None = None
    readiness: MeasuredReadinessVerdict | None = None
    blockers: tuple[str, ...] = ()
    detail: tuple[str, ...] = ()
    version: str = CONSUMPTION_VERSION

    @property
    def certification_track(self) -> str:
        if (
            self.status == STATUS_ELIGIBLE
            and self.sample is not None
            and self.account_scope.proven
            and self.fee_unit == FEE_UNIT_VENUE_VERIFIED
        ):
            return CERTIFICATION_TRACK_READY
        return CERTIFICATION_TRACK_BLOCKED

    @property
    def certification_blockers(self) -> tuple[str, ...]:
        """Why a sample may not enter the certification track (fail-closed)."""
        reasons: list[str] = []
        if not self.account_scope.proven:
            reasons.append(REASON_ACCOUNT_SCOPE_UNPROVEN)
        if self.fee_unit != FEE_UNIT_VENUE_VERIFIED:
            reasons.append(REASON_FEE_UNIT_UNVERIFIED)
        return tuple(reasons)

    @property
    def certification_sample(self) -> EconomicSample | None:
        """A sample may only enter the certification track when every gate held."""
        return self.sample if self.certification_track == CERTIFICATION_TRACK_READY else None

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "lifecycle": self.lifecycle.to_payload(),
            "status": self.status,
            "sample_id": None if self.sample is None else self.sample.economic_sample_id,
            "sample_state": self.sample_state,
            "sample_reason_code": self.sample_reason_code,
            "entry_fee": None if self.entry_fee is None else self.entry_fee.to_payload(),
            "exit_fee": None if self.exit_fee is None else self.exit_fee.to_payload(),
            "slippage": None if self.slippage is None else self.slippage.to_payload(),
            "funding": None if self.funding is None else self.funding.to_payload(),
            "account_scope": self.account_scope.to_payload(),
            "fee_unit": self.fee_unit,
            "eligibility": (
                None if self.eligibility is None else self.eligibility.to_payload()
            ),
            "readiness": None if self.readiness is None else self.readiness.to_payload(),
            "certification_track": self.certification_track,
            "certification_blockers": list(self.certification_blockers),
            "blockers": list(self.blockers),
            "detail": list(self.detail),
        }


def consume_lifecycle(
    *,
    fills: Sequence[RealFill],
    binding: SampleBinding,
    entry_fill_ids: Sequence[str],
    exit_fill_ids: Sequence[str] = (),
    grouping_rule_ref: str = RUNTIME_FILL_PAIRING_RULE,
    funding: FundingTruth | None = None,
    sign_convention: Any | None = None,
    arrival_bbo_store: ArrivalBboStore | None = None,
    venue: str = BBO_LIVE_VENUE,
    feedback_components: Sequence[str] = (),
) -> LifecycleConsumption:
    """Consume one declared lifecycle into a fail-closed economic verdict.

    The HG-13 sample is returned only when HG-13 itself produced ``COMPLETE``
    *and* every cost component is authoritative. The certification track is a
    separate, additional gate (account scope), so a measurement sample can never
    slip into evidence by accident.
    """
    declared = declare_lifecycle(
        fills=fills,
        entry_fill_ids=entry_fill_ids,
        exit_fill_ids=exit_fill_ids,
        grouping_rule_ref=grouping_rule_ref,
    )
    by_id = {fill.fill_id: fill for fill in fills}
    entry_fills = [by_id[fid] for fid in declared.entry_fill_ids]
    exit_fills = [by_id[fid] for fid in declared.exit_fill_ids]

    entry_fee = leg_fee_cost(entry_fills, leg_role=LEG_ENTRY)
    exit_fee = leg_fee_cost(exit_fills, leg_role=LEG_EXIT)
    slippage = consume_lifecycle_slippage(
        declared, fills, venue=venue, store=arrival_bbo_store
    )
    funding_truth = funding if funding is not None else funding_unknown()
    account_scope = account_scope_declaration()

    blockers: list[str] = list(declared.reasons)
    detail: list[str] = list(declared.reasons)
    if declared.unclosed:
        blockers.append("UNCLOSED_LIFECYCLE")
        detail.append("UNCLOSED_LIFECYCLE")
        return LifecycleConsumption(
            lifecycle=declared,
            status=STATUS_NOT_ELIGIBLE,
            sample=None,
            sample_state="EXCLUDE",
            sample_reason_code="UNCLOSED_LIFECYCLE",
            entry_fee=entry_fee,
            exit_fee=exit_fee,
            slippage=slippage,
            funding=funding_truth,
            account_scope=account_scope,
            blockers=tuple(dict.fromkeys(blockers)),
            detail=tuple(dict.fromkeys(detail)),
        )

    for leg in (entry_fee, exit_fee):
        if not leg.usable:
            blockers.append(REASON_FEE_LEG_UNKNOWN)
            detail.extend(leg.reasons or (REASON_FEE_UNKNOWN,))
    if not slippage.complete:
        blockers.append(REASON_SLIPPAGE_LEG_INCOMPLETE)
        detail.extend(slippage.reasons or (REASON_SLIPPAGE_NOT_MEASURED,))
    if not funding_truth.authoritative:
        blockers.append("FUNDING_NOT_AUTHORITATIVE")
        detail.append(funding_truth.status)

    fee_total = (
        entry_fee.fee_usdt + exit_fee.fee_usdt
        if entry_fee.usable and exit_fee.usable
        else None
    )
    # HG-13 settles in USDT while the HG-11 benchmark reports bps: the canonical
    # conversion helper turns the measured bps into USDT at the HG-13 entry
    # notional. The notional is read from HG-13 itself (a probe build), so this
    # module never re-implements the frozen formula.
    probe = build_sample_from_fills(
        entry_fills=entry_fills,
        exit_fills=exit_fills,
        binding=binding,
        grouping_rule_ref=declared.grouping_rule_ref,
        funding=funding_truth.amount_usdt,
    )
    slippage_usdt = slippage_bps_to_usdt(
        slippage_bps=slippage.total_bps, entry_notional=probe.entry_notional
    )
    sample = build_sample_from_fills(
        entry_fills=entry_fills,
        exit_fills=exit_fills,
        binding=binding,
        grouping_rule_ref=declared.grouping_rule_ref,
        slippage=slippage_usdt,
        funding=funding_truth.amount_usdt,
    )

    if sample.state != "COMPLETE":
        blockers.append(sample.reason_code or "SAMPLE_NOT_COMPLETE")
        detail.append(f"{sample.state}:{sample.reason_code}")
        return LifecycleConsumption(
            lifecycle=declared,
            status=STATUS_NOT_ELIGIBLE,
            sample=None,
            sample_state=sample.state,
            sample_reason_code=sample.reason_code,
            entry_fee=entry_fee,
            exit_fee=exit_fee,
            slippage=slippage,
            funding=funding_truth,
            account_scope=account_scope,
            blockers=tuple(dict.fromkeys(blockers)),
            detail=tuple(dict.fromkeys(detail)),
        )

    eligibility = evaluate_sample_cost_eligibility(
        sample=sample,
        fee_usdt=fee_total,
        funding=funding_truth.attribution,
        slippage_entry=slippage.entry.result,
        slippage_exit=None if slippage.exit is None else slippage.exit.result,
        feedback_components=[str(name) for name in feedback_components],
    )
    readiness = evaluate_measured_cost_readiness(
        sample=sample,
        fee_usdt=fee_total,
        funding=funding_truth.attribution,
        sign_convention=sign_convention,
        entry_binding=FillArrivalBinding(
            fill_id=declared.entry_fill_ids[0],
            observation_id=slippage.entry.result.observation_id,
            slippage=slippage.entry.result,
            reasons=slippage.entry.result.reasons,
        ),
        exit_binding=FillArrivalBinding(
            fill_id=declared.exit_fill_ids[0],
            observation_id=(
                "" if slippage.exit is None else slippage.exit.result.observation_id
            ),
            slippage=None if slippage.exit is None else slippage.exit.result,
            reasons=() if slippage.exit is None else slippage.exit.result.reasons,
        ),
        feedback_components=tuple(str(name) for name in feedback_components),
    )
    blockers.extend(eligibility.blockers)
    detail.extend(eligibility.detail)

    status = STATUS_NOT_ELIGIBLE
    if not blockers and eligibility.status == STATUS_ELIGIBLE:
        status = STATUS_ELIGIBLE
    elif eligibility.status == ELIGIBILITY_UNKNOWN and not blockers:
        status = ELIGIBILITY_UNKNOWN

    return LifecycleConsumption(
        lifecycle=declared,
        status=status,
        sample=sample,
        sample_state=sample.state,
        sample_reason_code=sample.reason_code,
        entry_fee=entry_fee,
        exit_fee=exit_fee,
        slippage=slippage,
        funding=funding_truth,
        account_scope=account_scope,
        eligibility=eligibility,
        readiness=readiness,
        blockers=tuple(dict.fromkeys(blockers)),
        detail=tuple(dict.fromkeys(detail)),
    )


# ---------------------------------------------------------------------------
# read-only runtime readers
# ---------------------------------------------------------------------------


def read_fill_truths(repository: Any, symbol: str | None = None) -> tuple[RealFill, ...]:
    """Read ``execution_fills`` (read-only) as :class:`RealFill` projections."""
    from sigforge.application.economic_lifecycle import parse_execution_fill

    rows = (
        repository.list_fills_for_symbol(symbol)
        if symbol
        else repository.list_fills(limit=10_000)
    )
    return tuple(parse_execution_fill(row) for row in rows)


def runtime_capability_matrix() -> dict[str, Any]:
    """Honest capability matrix (code readiness vs. real data availability).

    ``mode`` distinguishes what this bridge can *consume* from what the runtime
    actually *has*: an implemented consumer never implies available data, and a
    column that exists never implies a non-NULL value.
    """
    from sigforge.application.bbo_live_collector import EXECUTION_PATH_CAPTURE_STATUS
    from sigforge.application.funding_income_adapter import (
        EVIDENCE_CLASS_ACCOUNT_STATEMENT,
        SIGN_CONVENTION_VERIFIED,
    )

    return {
        "version": CONSUMPTION_VERSION,
        "code_ready": {
            "execution_truth_consumer": True,
            "declared_lifecycle": True,
            "multi_fill_lifecycle": True,
            "add_position_lifecycle": True,
            "fee_coherence_gate": True,
            "explicit_zero_fee": True,
            "arrival_bbo_consumer": True,
            "slippage_attribution": True,
            "funding_attribution_consumer": True,
            "cost_provenance": True,
            "economic_sample_producer": True,
        },
        "runtime_data": {
            "realized_funding_income_rows": "NOT_AVAILABLE",
            "continuous_arrival_bbo": "NOT_AVAILABLE",
            "account_scope": ACCOUNT_SCOPE_UNPROVEN,
            "fee_unit_provenance": FEE_UNIT_DECLARED,
            "sign_convention_verified": bool(SIGN_CONVENTION_VERIFIED),
            "account_statement_evidence_class": EVIDENCE_CLASS_ACCOUNT_STATEMENT,
            "execution_path_capture_status": EXECUTION_PATH_CAPTURE_STATUS,
        },
        "never_inferred": (
            "market_data_funding_rate",
            "conservative_tca",
            "fixture_values",
            "ohlcv_or_ticker_benchmark",
            "api_key_fingerprint_as_account_identity",
            "base_asset_fee_as_usdt_without_a_declared_conversion",
        ),
    }


__all__ = [
    "ACCOUNT_SCOPE_PROVEN",
    "ACCOUNT_SCOPE_UNPROVEN",
    "AccountScope",
    "CERTIFICATION_TRACK_BLOCKED",
    "CERTIFICATION_TRACK_READY",
    "CONSUMPTION_VERSION",
    "DeclaredLifecycle",
    "FEE_STATE_EXPLICIT_ZERO",
    "FEE_STATE_INCOHERENT",
    "FEE_STATE_MEASURED",
    "FEE_STATE_UNKNOWN",
    "FEE_UNIT_DECLARED",
    "FEE_UNIT_VENUE_VERIFIED",
    "FeeTruth",
    "FundingTruth",
    "LegFeeCost",
    "LegSlippage",
    "LifecycleConsumption",
    "LifecycleDeclarationError",
    "LifecycleSlippage",
    "STATUS_NOT_ELIGIBLE",
    "account_scope_declaration",
    "classify_fee",
    "consume_funding",
    "consume_leg_slippage",
    "consume_lifecycle",
    "consume_lifecycle_slippage",
    "declare_lifecycle",
    "funding_unknown",
    "fee_unit_provenance",
    "leg_fee_cost",
    "read_fill_truths",
    "runtime_capability_matrix",
]
