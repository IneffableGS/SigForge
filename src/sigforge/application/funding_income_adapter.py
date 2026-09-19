"""HG12-A realized funding venue truth adapter (contract + fixture only).

AUTHORIZED SCOPE (Human Gate HG-12)
-----------------------------------

~~~text
adapter contract / interface
normalization model
fixture adapter (offline, deterministic)
pagination semantics + stable event identity + deduplication
time-window / coverage semantics
sign-convention verification CONTRACT (verification itself stays unproven)
~~~

NOT AUTHORIZED / NOT DONE HERE
-----------------------------
* no real API key, no real secret, no live account endpoint, no network call:
  ``/fapi/v1/income`` enablement is the separate ``HG12-A-LIVE`` Human Gate
* no claim that the real venue sign convention has been verified:
  :data:`SIGN_CONVENTION_VERIFIED` is ``False`` and can only become True from a
  real venue account statement, never from a fixture
* no account-level aggregate is ever spread across lifecycles
* nothing is written: this module produces normalized records and coverage
  facts, and the caller decides whether to persist them

REUSE: attribution itself is performed by the HG-11 contract
(``funding_truth.attribute_lifecycle_funding`` with
``FUNDING_WINDOW_POLICY = [entry_ts, exit_ts)``); this module only supplies the
authoritative records and the coverage proof.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Protocol, Sequence

from sigforge.application.funding_truth import (
    FUNDING_WINDOW_POLICY,
    INCOME_TYPE_FUNDING_FEE,
    SOURCE_CLASS_ACCOUNTING_TRUTH,
    FundingAttribution,
    RealizedFundingEvent,
    RealizedFundingSource,
    attribute_lifecycle_funding,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp

FUNDING_ADAPTER_VERSION = "hg12-funding-income-adapter-v1"

#: Real venue income rows are account statements - never fixtures.
EVIDENCE_CLASS_ACCOUNT_STATEMENT = "REAL_VENUE_ACCOUNT_STATEMENT"
EVIDENCE_CLASS_FIXTURE = "FIXTURE"

#: Declared Binance income field mapping (only real, observed field names).
_BINANCE_FIELD_MAP: dict[str, str] = {
    "event_id": "tranId",
    "symbol": "symbol",
    "income_type": "incomeType",
    "amount": "income",
    "asset": "asset",
    "occurred_at_utc": "time",
    "raw_reference": "info",
}

REASON_ADAPTER_UNAVAILABLE = "FUNDING_ADAPTER_UNAVAILABLE"
REASON_PAGE_MALFORMED = "FUNDING_PAGE_MALFORMED"
REASON_PAGINATION_INCOMPLETE = "FUNDING_PAGINATION_INCOMPLETE"
REASON_PAGINATION_LOOP = "FUNDING_PAGINATION_CURSOR_LOOP"
REASON_COVERAGE_INCOMPLETE = "FUNDING_COVERAGE_INCOMPLETE"
REASON_DUPLICATE_EVENT = "FUNDING_DUPLICATE_EVENT"
REASON_ACCOUNT_SCOPE_MISMATCH = "FUNDING_ACCOUNT_SCOPE_MISMATCH"
REASON_SIGN_CONVENTION_UNVERIFIED = "FUNDING_SIGN_CONVENTION_UNVERIFIED"
REASON_ASSET_MISSING = "FUNDING_ASSET_MISSING"

#: Runtime fact: the real venue income adapter does not exist yet.
SIGN_CONVENTION_VERIFIED = False

#: Deferred capability (own Human Gate).
DEFERRED_CAPABILITIES: tuple[dict[str, str], ...] = (
    {
        "id": "HG12-A-LIVE",
        "status": "DEFERRED HUMAN GATE",
        "reason": "real /fapi/v1/income access needs account read permission and"
        " credentials; sign convention must be verified on real income rows",
    },
)


@dataclass(frozen=True)
class VenueIncomeRecord:
    """One normalized venue income row (superset of the HG-11 event contract)."""

    event_id: str
    venue: str
    account_scope: str
    symbol: str
    income_type: str
    amount: Decimal
    asset: str
    occurred_at_utc: str
    source_ref: str
    raw_reference: str = ""

    @property
    def identity(self) -> str:
        """Stable event identity (venue + account scope + venue event id)."""
        return f"{self.venue}|{self.account_scope}|{self.event_id}"

    def to_realized_funding_event(self) -> RealizedFundingEvent:
        return RealizedFundingEvent(
            event_id=self.event_id,
            symbol=self.symbol,
            venue=self.venue,
            amount_usdt=self.amount,
            occurred_at_utc=self.occurred_at_utc,
            income_type=self.income_type,
            source_ref=self.source_ref,
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "venue": self.venue,
            "account_scope": self.account_scope,
            "symbol": self.symbol,
            "income_type": self.income_type,
            "amount": str(self.amount),
            "asset": self.asset,
            "occurred_at_utc": self.occurred_at_utc,
            "source_ref": self.source_ref,
            "raw_reference": self.raw_reference,
        }


@dataclass(frozen=True)
class IncomePage:
    """One page of venue income rows plus the window that page covers."""

    records: tuple[VenueIncomeRecord, ...] = ()
    coverage_start_utc: str = ""
    coverage_end_utc: str = ""
    next_cursor: str | None = None
    has_more: bool = False
    source_ref: str = ""


class FundingIncomeAdapter(Protocol):
    """Read-only venue income source (executed by a fixture today)."""

    source_ref: str
    venue: str
    account_scope: str
    available: bool

    def fetch_page(self, cursor: str | None) -> IncomePage:  # pragma: no cover
        ...


@dataclass(frozen=True)
class FixtureIncomeAdapter:
    """Deterministic offline adapter (tests only; never production truth)."""

    pages: tuple[IncomePage, ...]
    source_ref: str = "fixture-income"
    venue: str = "binance_usdm"
    account_scope: str = "fixture-account"
    available: bool = True
    evidence_class: str = EVIDENCE_CLASS_FIXTURE

    def fetch_page(self, cursor: str | None) -> IncomePage:
        """Return the page at ``cursor`` verbatim (the fixture never invents one).

        A page that claims ``has_more`` without a cursor is a real adapter bug
        and must surface as ``REASON_PAGINATION_INCOMPLETE`` rather than being
        papered over here.
        """
        index = 0 if cursor is None else int(cursor)
        if index >= len(self.pages):
            return IncomePage(source_ref=self.source_ref)
        return self.pages[index]


@dataclass(frozen=True)
class IncomeWindow:
    """Deduplicated income records plus the coverage proof for one window."""

    records: tuple[VenueIncomeRecord, ...]
    coverage_start_utc: str
    coverage_end_utc: str
    pages_fetched: int
    complete: bool
    reasons: tuple[str, ...] = field(default=())
    duplicate_identities: tuple[str, ...] = field(default=())
    source_ref: str = ""
    adapter_available: bool = True
    version: str = FUNDING_ADAPTER_VERSION

    def covers(self, *, start_utc: str, end_utc: str) -> bool:
        try:
            return (
                canonical_timestamp(self.coverage_start_utc)
                <= canonical_timestamp(start_utc)
                and canonical_timestamp(self.coverage_end_utc)
                >= canonical_timestamp(end_utc)
            )
        except Exception:  # noqa: BLE001 - unparsable coverage is not coverage
            return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "records": [record.to_payload() for record in self.records],
            "coverage_start_utc": self.coverage_start_utc,
            "coverage_end_utc": self.coverage_end_utc,
            "pages_fetched": self.pages_fetched,
            "complete": self.complete,
            "reasons": list(self.reasons),
            "duplicate_identities": list(self.duplicate_identities),
            "source_ref": self.source_ref,
            "adapter_available": self.adapter_available,
        }


@dataclass(frozen=True)
class SignConventionSample:
    """One observed (side, venue amount) pair used to verify the sign rule."""

    side: str
    venue_amount: Decimal
    evidence_class: str = EVIDENCE_CLASS_FIXTURE
    evidence_ref: str = ""


@dataclass(frozen=True)
class SignConventionEvidence:
    """Verification status of ``funding_cost_usdt = -sum(venue amounts)``."""

    verified: bool
    rule: str = "funding_cost_usdt = -sum(venue_signed_amounts)"
    sample_count: int = 0
    reasons: tuple[str, ...] = field(default=())
    evidence_class: str = EVIDENCE_CLASS_FIXTURE

    def to_payload(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "rule": self.rule,
            "sample_count": self.sample_count,
            "reasons": list(self.reasons),
            "evidence_class": self.evidence_class,
        }


def normalize_income_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    venue: str,
    account_scope: str,
    source_ref: str = "",
) -> tuple[VenueIncomeRecord, ...]:
    """Normalize raw venue income rows (fail-closed on malformed fields)."""
    records: list[VenueIncomeRecord] = []
    for raw in rows:
        # ``incomeId`` is the real USDⓈ-M futures income id; ``tranId`` is the
        # spot/legacy name. Both map to the same normalized field.
        event_id = str(_pick(raw, "event_id", "incomeId", "tranId", "id") or "")
        symbol = str(_pick(raw, "symbol", "s") or "")
        raw_amount = _pick(raw, "amount", "income")
        occurred = _pick(raw, "occurred_at_utc", "time", "timestamp")
        asset = str(_pick(raw, "asset", "a") or "")
        income_type = str(_pick(raw, "income_type", "incomeType") or INCOME_TYPE_FUNDING_FEE)
        if not event_id or not symbol or raw_amount is None or occurred is None:
            raise ValueError(f"{REASON_PAGE_MALFORMED}:{event_id or 'unknown'}")
        if not asset:
            raise ValueError(f"{REASON_ASSET_MISSING}:{event_id}")
        try:
            amount = Decimal(str(raw_amount))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{REASON_PAGE_MALFORMED}:{event_id}") from exc
        if not amount.is_finite():
            raise ValueError(f"{REASON_PAGE_MALFORMED}:{event_id}")
        text = str(occurred)
        if text.isdigit():
            raise ValueError(f"{REASON_PAGE_MALFORMED}:{event_id}:epoch_not_iso")
        records.append(
            VenueIncomeRecord(
                event_id=event_id,
                venue=venue,
                account_scope=account_scope,
                symbol=symbol,
                income_type=income_type,
                amount=amount,
                asset=asset,
                occurred_at_utc=text,
                source_ref=source_ref or str(_pick(raw, "source_ref", "source") or ""),
                raw_reference=str(_pick(raw, "raw_reference", "info") or ""),
            )
        )
    return tuple(records)


def collect_income_window(
    adapter: FundingIncomeAdapter | None,
    *,
    start_utc: str,
    end_utc: str,
    max_pages: int = 50,
) -> IncomeWindow:
    """Page through the adapter, dedupe by stable identity and prove coverage."""
    if adapter is None or not getattr(adapter, "available", False):
        return IncomeWindow(
            records=(),
            coverage_start_utc="",
            coverage_end_utc="",
            pages_fetched=0,
            complete=False,
            reasons=(REASON_ADAPTER_UNAVAILABLE,),
            adapter_available=False,
        )

    seen: dict[str, VenueIncomeRecord] = {}
    duplicates: list[str] = []
    coverage_start = ""
    coverage_end = ""
    cursor: str | None = None
    visited: set[str] = set()
    reasons: list[str] = []
    pages = 0
    complete = False
    while pages < int(max_pages):
        page = adapter.fetch_page(cursor)
        pages += 1
        if page.source_ref and not adapter.source_ref:  # pragma: no cover
            pass
        try:
            page_start = canonical_timestamp(page.coverage_start_utc)
            page_end = canonical_timestamp(page.coverage_end_utc)
        except Exception:  # noqa: BLE001 - an unparsable page is not coverage
            reasons.append(REASON_PAGE_MALFORMED)
            break
        coverage_start = (
            page_start if not coverage_start else min(coverage_start, page_start)
        )
        coverage_end = page_end if not coverage_end else max(coverage_end, page_end)
        for record in page.records:
            if record.account_scope != adapter.account_scope:
                reasons.append(REASON_ACCOUNT_SCOPE_MISMATCH)
                return IncomeWindow(
                    records=tuple(sorted(seen.values(), key=lambda r: r.identity)),
                    coverage_start_utc=coverage_start,
                    coverage_end_utc=coverage_end,
                    pages_fetched=pages,
                    complete=False,
                    reasons=tuple(dict.fromkeys(reasons)),
                    duplicate_identities=tuple(sorted(set(duplicates))),
                    source_ref=adapter.source_ref,
                )
            if record.identity in seen:
                duplicates.append(record.identity)
                continue
            seen[record.identity] = record
        if not page.has_more:
            complete = True
            break
        cursor = page.next_cursor
        if cursor is None:
            reasons.append(REASON_PAGINATION_INCOMPLETE)
            break
        if cursor in visited:
            reasons.append(REASON_PAGINATION_LOOP)
            break
        visited.add(cursor)

    if pages >= int(max_pages) and not complete:
        reasons.append(REASON_PAGINATION_INCOMPLETE)

    window = IncomeWindow(
        records=tuple(sorted(seen.values(), key=lambda r: r.identity)),
        coverage_start_utc=coverage_start,
        coverage_end_utc=coverage_end,
        pages_fetched=pages,
        complete=complete and not reasons,
        reasons=tuple(dict.fromkeys(reasons)),
        duplicate_identities=tuple(sorted(set(duplicates))),
        source_ref=adapter.source_ref,
    )
    if not window.covers(start_utc=start_utc, end_utc=end_utc):
        return IncomeWindow(
            records=window.records,
            coverage_start_utc=window.coverage_start_utc,
            coverage_end_utc=window.coverage_end_utc,
            pages_fetched=window.pages_fetched,
            complete=False,
            reasons=tuple(dict.fromkeys((*window.reasons, REASON_COVERAGE_INCOMPLETE))),
            duplicate_identities=window.duplicate_identities,
            source_ref=window.source_ref,
        )
    return window


def attribute_funding_from_adapter(
    adapter: FundingIncomeAdapter | None,
    *,
    symbol: str,
    entry_ts_utc: str,
    exit_ts_utc: str,
    max_pages: int = 50,
) -> tuple[FundingAttribution, SignConventionEvidence]:
    """Attribute lifecycle funding from an adapter, keeping coverage fail-closed.

    ``NO EVENT != ZERO``: a lifecycle receives ``ZERO_ASSERTED`` only when the
    adapter proved complete coverage of ``[entry_ts, exit_ts)``.
    """
    evidence = verify_sign_convention(())
    if adapter is None or not getattr(adapter, "available", False):
        return (
            FundingAttribution(
                status="UNKNOWN", reasons=(REASON_ADAPTER_UNAVAILABLE,)
            ),
            evidence,
        )
    window = collect_income_window(
        adapter, start_utc=entry_ts_utc, end_utc=exit_ts_utc, max_pages=max_pages
    )
    if not window.complete:
        return (
            FundingAttribution(
                status="UNKNOWN",
                reasons=tuple(window.reasons) or (REASON_COVERAGE_INCOMPLETE,),
                source_ref=window.source_ref,
            ),
            evidence,
        )
    source = RealizedFundingSource(
        source_ref=window.source_ref or getattr(adapter, "source_ref", ""),
        venue=adapter.venue,
        coverage_start_utc=window.coverage_start_utc,
        coverage_end_utc=window.coverage_end_utc,
        available=True,
        source_class=SOURCE_CLASS_ACCOUNTING_TRUTH,
    )
    attribution = attribute_lifecycle_funding(
        symbol=symbol,
        venue=adapter.venue,
        entry_ts_utc=entry_ts_utc,
        exit_ts_utc=exit_ts_utc,
        source=source,
        events=tuple(record.to_realized_funding_event() for record in window.records),
    )
    return attribution, evidence


def verify_sign_convention(
    samples: Sequence[SignConventionSample],
) -> SignConventionEvidence:
    """Verify ``funding_cost_usdt = -sum(venue amounts)`` against REAL evidence.

    Fixtures can never verify the convention: only rows whose
    ``evidence_class`` is :data:`EVIDENCE_CLASS_ACCOUNT_STATEMENT` count, and a
    long position paying funding must then show a negative venue amount.
    """
    if not samples:
        return SignConventionEvidence(
            verified=False,
            sample_count=0,
            reasons=(REASON_SIGN_CONVENTION_UNVERIFIED,),
        )
    if any(sample.evidence_class != EVIDENCE_CLASS_ACCOUNT_STATEMENT for sample in samples):
        return SignConventionEvidence(
            verified=False,
            sample_count=len(samples),
            reasons=(REASON_SIGN_CONVENTION_UNVERIFIED, "FIXTURE_EVIDENCE_NOT_ACCOUNT_STATEMENT"),
            evidence_class=EVIDENCE_CLASS_FIXTURE,
        )
    for sample in samples:
        if sample.side.lower() == "long" and sample.venue_amount > 0:
            return SignConventionEvidence(
                verified=False,
                sample_count=len(samples),
                reasons=("SIGN_CONVENTION_CONTRADICTED_BY_VENUE_ROW",),
                evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
            )
    return SignConventionEvidence(
        verified=True,
        sample_count=len(samples),
        evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    )


def adapter_availability() -> dict[str, Any]:
    """Runtime fact: no real venue income adapter exists (fixture only)."""
    return {
        "version": FUNDING_ADAPTER_VERSION,
        "sign_convention_verified": SIGN_CONVENTION_VERIFIED,
        "window_policy": FUNDING_WINDOW_POLICY,
        "adapters": [],
        "deferred": [dict(item) for item in DEFERRED_CAPABILITIES],
    }


def _pick(row: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    for key, mapped in _BINANCE_FIELD_MAP.items():
        if mapped in names and key in row:  # pragma: no cover - defensive
            return row[key]
    return None
