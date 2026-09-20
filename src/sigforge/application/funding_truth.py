"""HG11-2 realized funding accounting contract (Option A, Human approved).

APPROVED SEMANTICS
------------------

~~~text
funding rate      = MARKET_DATA       (an estimate; never realized funding)
realized funding  = ACCOUNTING_TRUTH  (venue income history, per lifecycle)
~~~

The realized funding of one lifecycle is derived **only** from authoritative
venue income events, attributed to the lifecycle window, and summed:

~~~text
funding_cost_usdt = - sum(venue_signed_amount_usdt for events in window)
                     (positive = the strategy paid funding)
~~~

Two invariants this module enforces mechanically:

~~~text
NO EVENT            !=  ZERO FUNDING
authority says zero ==  a COMPLETE coverage window that contains no event
~~~

DELIBERATELY NOT IMPLEMENTED HERE
---------------------------------
* no venue income adapter, no credentials, no network access, no live account
  read: the real ``/fapi/v1/income`` connection requires account permissions and
  is DEFERRED to its own Human Gate (recorded in
  :data:`DEFERRED_CAPABILITIES`)
* a funding *rate* can never be converted into realized funding here: a source
  that declares ``MARKET_DATA`` is rejected outright
* this module never writes a store, ledger, artifact or evidence object

HG12-D FINAL CLOSE NOTE (matrix consistency, no capability change)
-----------------------------------------------------------------
The read-only Binance income adapter now EXISTS in
``application/binance_funding_income.py`` (HG12-A-LIVE, commit 1c0035d) and is
exercised against the real venue, but nothing calls it from a runtime path, no
authoritative income row has been obtained (the live probe returned
``AUTH_ERROR``), and ``SIGN_CONVENTION_VERIFIED`` stays ``False``. This module's
own :data:`FUNDING_ADAPTERS_IMPLEMENTED` therefore stays empty: it means "no
adapter is wired into the runtime", never "no adapter exists".

WINDOW POLICY (declared, not inferred)
--------------------------------------
:data:`FUNDING_WINDOW_POLICY` fixes the attribution boundary at the half-open
interval ``[entry_ts, exit_ts)``: the position exists from its entry timestamp
inclusive up to (but not including) its exit timestamp. The policy is a declared
contract constant so it is auditable and testable rather than implicit.

VENUE SIGN CONVENTION (adapter-level, deferred)
----------------------------------------------
``amount_usdt`` is the **venue-signed account cash flow** (positive = credited to
the account). The sign convention of a specific venue response must be verified
against real income rows when the adapter is implemented; until then this module
only accepts already-signed accounting amounts and never guesses a sign.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

from sigforge.contracts.canonical_serialization import canonical_timestamp

FUNDING_ACCOUNTING_VERSION = "hg11-funding-accounting-v1"

#: Source classes (mirrors cost_semantics vocabulary; kept local to avoid a
#: circular import - the values are asserted equal by the test matrix).
SOURCE_CLASS_ACCOUNTING_TRUTH = "ACCOUNTING_TRUTH"
SOURCE_CLASS_MARKET_DATA = "MARKET_DATA"

#: Venue income category that represents a funding settlement.
INCOME_TYPE_FUNDING_FEE = "FUNDING_FEE"

#: Declared attribution boundary: [entry_ts, exit_ts).
FUNDING_WINDOW_POLICY = "half_open__entry_inclusive_exit_exclusive"

#: Attribution statuses.
STATUS_ATTRIBUTED = "ATTRIBUTED"
STATUS_ZERO_ASSERTED = "ZERO_ASSERTED"
STATUS_UNKNOWN = "UNKNOWN"

# -- reason codes ----------------------------------------------------------

REASON_SOURCE_UNAVAILABLE = "FUNDING_SOURCE_UNAVAILABLE"
REASON_WINDOW_UNCOVERED = "FUNDING_SOURCE_WINDOW_UNCOVERED"
REASON_SOURCE_NOT_ACCOUNTING_TRUTH = "FUNDING_SOURCE_NOT_ACCOUNTING_TRUTH"
REASON_RATE_IS_NOT_REALIZED = "FUNDING_RATE_IS_NOT_REALIZED"
REASON_EVENT_MALFORMED = "FUNDING_EVENT_MALFORMED"
REASON_EVENT_WRONG_SYMBOL = "FUNDING_EVENT_WRONG_SYMBOL"
REASON_EVENT_WRONG_VENUE = "FUNDING_EVENT_WRONG_VENUE"
REASON_EVENT_WRONG_INCOME_TYPE = "FUNDING_EVENT_WRONG_INCOME_TYPE"
REASON_EVENT_DUPLICATE = "FUNDING_EVENT_DUPLICATE"
REASON_EVENT_OUTSIDE_WINDOW = "FUNDING_EVENT_OUTSIDE_WINDOW"
REASON_WINDOW_INVALID = "FUNDING_WINDOW_INVALID"
REASON_AGGREGATE_NOT_LIFECYCLE_BOUND = "FUNDING_AGGREGATE_NOT_LIFECYCLE_BOUND"

#: No venue income adapter exists in SigForge. Appending an entry here is the
#: explicit act of wiring a real accounting source (own Human Gate).
FUNDING_ADAPTERS_IMPLEMENTED: tuple[str, ...] = ()

#: Capabilities that stay deferred until their own Human Gate.
DEFERRED_CAPABILITIES: tuple[dict[str, str], ...] = (
    {
        "id": "VENUE_INCOME_ADAPTER",
        "status": "DEFERRED",
        "reason": "requires account read permission / credentials / live access",
    },
    {
        "id": "VENUE_INCOME_SIGN_CONVENTION",
        "status": "DEFERRED",
        "reason": "must be verified against real income rows before use",
    },
)


@dataclass(frozen=True)
class RealizedFundingEvent:
    """One authoritative venue income row of type funding."""

    event_id: str
    symbol: str
    venue: str
    amount_usdt: Decimal
    occurred_at_utc: str
    income_type: str = INCOME_TYPE_FUNDING_FEE
    source_ref: str = ""

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "symbol": self.symbol,
            "venue": self.venue,
            "amount_usdt": str(self.amount_usdt),
            "income_type": self.income_type,
            "occurred_at_utc": self.occurred_at_utc,
            "source_ref": self.source_ref,
        }

    @classmethod
    def from_mapping(cls, row: Mapping[str, Any], *, venue: str, source_ref: str = "") -> "RealizedFundingEvent":
        """Parse one venue income row (fail-closed on malformed values)."""
        event_id = str(row.get("event_id") or row.get("tranId") or "")
        symbol = str(row.get("symbol") or "")
        occurred = str(row.get("occurred_at_utc") or row.get("time") or "")
        income_type = str(row.get("income_type") or INCOME_TYPE_FUNDING_FEE)
        raw_amount = row.get("amount_usdt", row.get("income"))
        if not event_id or not symbol or not occurred or raw_amount is None:
            raise ValueError(f"{REASON_EVENT_MALFORMED}:{event_id or 'unknown'}")
        try:
            amount = Decimal(str(raw_amount))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{REASON_EVENT_MALFORMED}:{event_id}") from exc
        if not amount.is_finite():
            raise ValueError(f"{REASON_EVENT_MALFORMED}:{event_id}")
        if isinstance(occurred, (int, float)) or occurred.isdigit():
            raise ValueError(f"{REASON_EVENT_MALFORMED}:{event_id}:epoch_not_iso")
        return cls(
            event_id=event_id,
            symbol=symbol,
            venue=str(row.get("venue") or venue),
            amount_usdt=amount,
            occurred_at_utc=occurred,
            income_type=income_type,
            source_ref=source_ref or str(row.get("source_ref") or ""),
        )


@dataclass(frozen=True)
class RealizedFundingSource:
    """Declared authority over a venue income window.

    ``coverage_start_utc`` / ``coverage_end_utc`` are what the authority claims
    to have covered. A window outside that coverage can never be attributed -
    "no data" is never read as "no funding".
    """

    source_ref: str
    venue: str
    coverage_start_utc: str
    coverage_end_utc: str
    available: bool = True
    source_class: str = SOURCE_CLASS_ACCOUNTING_TRUTH

    def covers(self, *, start_utc: str, end_utc: str) -> bool:
        try:
            return (canonical_timestamp(self.coverage_start_utc) <= canonical_timestamp(start_utc)) and (
                canonical_timestamp(self.coverage_end_utc) >= canonical_timestamp(end_utc)
            )
        except Exception:  # noqa: BLE001 - unparsable coverage is not coverage
            return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "source_ref": self.source_ref,
            "venue": self.venue,
            "coverage_start_utc": self.coverage_start_utc,
            "coverage_end_utc": self.coverage_end_utc,
            "available": self.available,
            "source_class": self.source_class,
        }


@dataclass(frozen=True)
class FundingAttribution:
    """Per-lifecycle realized funding result (fail-closed)."""

    status: str
    amount_usdt: Decimal | None = None
    event_ids: tuple[str, ...] = field(default=())
    excluded_event_ids: tuple[str, ...] = field(default=())
    source_ref: str = ""
    reasons: tuple[str, ...] = field(default=())
    window_policy: str = FUNDING_WINDOW_POLICY
    version: str = FUNDING_ACCOUNTING_VERSION

    @property
    def authoritative(self) -> bool:
        return self.status in (STATUS_ATTRIBUTED, STATUS_ZERO_ASSERTED)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "amount_usdt": None if self.amount_usdt is None else str(self.amount_usdt),
            "event_ids": list(self.event_ids),
            "excluded_event_ids": list(self.excluded_event_ids),
            "source_ref": self.source_ref,
            "reasons": list(self.reasons),
            "window_policy": self.window_policy,
        }


def attribute_lifecycle_funding(
    *,
    symbol: str,
    venue: str,
    entry_ts_utc: str,
    exit_ts_utc: str,
    source: RealizedFundingSource | None,
    events: Iterable[RealizedFundingEvent] = (),
) -> FundingAttribution:
    """Attribute realized funding to one lifecycle window (fail-closed).

    Returns ``UNKNOWN`` whenever the authority is missing, unavailable, not
    accounting truth, or does not cover the whole window. A complete covered
    window with no events is ``ZERO_ASSERTED`` (authority says zero) - which is
    strictly different from "no data".
    """
    try:
        start = canonical_timestamp(entry_ts_utc)
        end = canonical_timestamp(exit_ts_utc)
    except Exception:  # noqa: BLE001 - an unparsable window cannot be attributed
        return FundingAttribution(
            status=STATUS_UNKNOWN, reasons=(REASON_WINDOW_INVALID,)
        )
    if start >= end:
        return FundingAttribution(
            status=STATUS_UNKNOWN, reasons=(REASON_WINDOW_INVALID,)
        )

    if source is None or not source.available:
        return FundingAttribution(
            status=STATUS_UNKNOWN, reasons=(REASON_SOURCE_UNAVAILABLE,)
        )
    if source.source_class == SOURCE_CLASS_MARKET_DATA:
        return FundingAttribution(
            status=STATUS_UNKNOWN,
            source_ref=source.source_ref,
            reasons=(REASON_RATE_IS_NOT_REALIZED,),
        )
    if source.source_class != SOURCE_CLASS_ACCOUNTING_TRUTH:
        return FundingAttribution(
            status=STATUS_UNKNOWN,
            source_ref=source.source_ref,
            reasons=(REASON_SOURCE_NOT_ACCOUNTING_TRUTH,),
        )
    if not source.covers(start_utc=start, end_utc=end):
        return FundingAttribution(
            status=STATUS_UNKNOWN,
            source_ref=source.source_ref,
            reasons=(REASON_WINDOW_UNCOVERED,),
        )

    seen: set[str] = set()
    total = Decimal("0")
    inside: list[str] = []
    outside: list[str] = []
    for event in events:
        reasons = _event_reasons(event, symbol=symbol, venue=venue)
        if reasons:
            return FundingAttribution(
                status=STATUS_UNKNOWN,
                source_ref=source.source_ref,
                reasons=reasons,
            )
        if event.event_id in seen:
            return FundingAttribution(
                status=STATUS_UNKNOWN,
                source_ref=source.source_ref,
                reasons=(f"{REASON_EVENT_DUPLICATE}:{event.event_id}",),
            )
        seen.add(event.event_id)
        occurred = canonical_timestamp(event.occurred_at_utc)
        if start <= occurred < end:  # declared half-open [entry, exit)
            inside.append(event.event_id)
            total += event.amount_usdt
        else:
            outside.append(event.event_id)

    if not inside:
        return FundingAttribution(
            status=STATUS_ZERO_ASSERTED,
            amount_usdt=Decimal("0"),
            excluded_event_ids=tuple(sorted(outside)),
            source_ref=source.source_ref,
        )
    return FundingAttribution(
        status=STATUS_ATTRIBUTED,
        amount_usdt=-total,  # cost positive when the account paid funding
        event_ids=tuple(sorted(inside)),
        excluded_event_ids=tuple(sorted(outside)),
        source_ref=source.source_ref,
    )


def funding_cost_usdt(attribution: FundingAttribution | None) -> Decimal | None:
    """Cost (positive = paid) or ``None`` when the attribution is not authoritative."""
    if attribution is None or not attribution.authoritative:
        return None
    return attribution.amount_usdt


def funding_source_availability() -> dict[str, Any]:
    """Which venue income adapters exist today (none) and what is deferred."""
    return {
        "version": FUNDING_ACCOUNTING_VERSION,
        "adapters": list(FUNDING_ADAPTERS_IMPLEMENTED),
        "available": bool(FUNDING_ADAPTERS_IMPLEMENTED),
        "deferred": [dict(item) for item in DEFERRED_CAPABILITIES],
    }


def reject_market_data_as_realized_funding(source_class: str) -> tuple[str, ...]:
    """Explicit guard: MARKET_DATA can never be realized funding."""
    if source_class == SOURCE_CLASS_MARKET_DATA:
        return (REASON_RATE_IS_NOT_REALIZED,)
    return ()


def _event_reasons(
    event: RealizedFundingEvent, *, symbol: str, venue: str
) -> tuple[str, ...]:
    if not event.event_id:
        return (f"{REASON_EVENT_MALFORMED}:{event.event_id}",)
    if str(event.symbol) != str(symbol):
        return (f"{REASON_EVENT_WRONG_SYMBOL}:{event.event_id}",)
    if str(event.venue) != str(venue):
        return (f"{REASON_EVENT_WRONG_VENUE}:{event.event_id}",)
    if str(event.income_type) != INCOME_TYPE_FUNDING_FEE:
        return (f"{REASON_EVENT_WRONG_INCOME_TYPE}:{event.event_id}",)
    if not isinstance(event.amount_usdt, Decimal) or not event.amount_usdt.is_finite():
        return (f"{REASON_EVENT_MALFORMED}:{event.event_id}",)
    try:
        canonical_timestamp(event.occurred_at_utc)
    except Exception:  # noqa: BLE001 - an unparsable event time cannot be attributed
        return (f"{REASON_EVENT_MALFORMED}:{event.event_id}",)
    return ()


def aggregate_is_lifecycle_bound(attributions: Sequence[FundingAttribution]) -> bool:
    """An aggregate is only valid when every member is lifecycle-bound.

    Used by callers that would otherwise be tempted to spread an account-level
    total across lifecycles.
    """
    if not attributions:
        return False
    return all(item.authoritative for item in attributions)
