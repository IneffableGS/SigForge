"""Frozen-Zone-independent provenance binding for Futures measurement.

This module is the *wiring* between already-persisted/observable venue truth and
the Futures measurement contracts. It adds no formula and no authority:
arrival-BBO attribution reuses the HG11-3 benchmark (local-receive clock, B3),
funding reuses the HG11-2 accounting-truth attribution, and fee/commission
comes only from a real fill.

FAIL-CLOSED RULES
-----------------
* an unobserved value stays UNKNOWN: a missing commission never becomes ``0``,
  and a declared maker/taker rate can never stand in for a real fill's fee;
* a funding *rate* is never realized funding, and an uncovered income window is
  UNKNOWN rather than ``NONE_OBSERVED``;
* a position quantity that cannot be read is UNKNOWN, never "flat";
* nothing here submits, cancels or mutates anything on the venue.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Any, Mapping, Protocol

from sigforge.application.bbo_live_collector import (
    MAX_STALENESS_MS,
    VENUE as BBO_VENUE,
    bind_fill_arrival_by_receive_time,
)
from sigforge.application.benchmark_truth import (
    LEG_ENTRY,
    LEG_EXIT,
    STATUS_ATTRIBUTED,
    SlippageResult,
)
from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    attribute_funding_from_adapter,
)
from sigforge.application.funding_truth import (
    STATUS_ATTRIBUTED as FUNDING_ATTRIBUTED,
    STATUS_ZERO_ASSERTED as FUNDING_ZERO_ASSERTED,
)
from sigforge.application.sample_cost_eligibility import slippage_bps_to_usdt
from sigforge.contracts.canonical_serialization import canonical_timestamp

#: bm-economic-edge-roundtrip-v1 canonical slippage quantum (Human Decision 2026-09-26,
#: Measurement Plane): raw arrival-BBO/fill-derived bps -> quantize(1e-6, ROUND_HALF_EVEN)
#: -> canonical bps -> canonical USDT -> canonical net_pnl -> existing net_bps quantum.
#: The RAW measurement (bps / USDT / net_pnl) stays at full precision in the append-only
#: evidence record; only the canonical representation is quantized.
SLIPPAGE_BPS_QUANTUM = Decimal("0.000001")
from sigforge.contracts.futures_measurement import (
    FeeProvenance,
    FlatVerification,
    FundingProvenance,
    TradeFill,
)

FUTURES_PROVENANCE_VERSION = "futures-measurement-provenance-v1"

FEE_STATUS_OBSERVED = "OBSERVED"
FEE_STATUS_UNKNOWN = "UNKNOWN"

FLAT_STATUS_FLAT = "FLAT"
FLAT_STATUS_NOT_FLAT = "NOT_FLAT"
FLAT_STATUS_UNKNOWN = "UNKNOWN"

FUNDING_STATUS_REALIZED = "REALIZED"
FUNDING_STATUS_NONE_OBSERVED = "NONE_OBSERVED"
FUNDING_STATUS_UNKNOWN = "UNKNOWN"

REASON_FILL_MISSING = "FILL_MISSING"
REASON_FEE_COMMISSION_MISSING = "FEE_COMMISSION_MISSING"
REASON_FEE_ASSET_MISSING = "FEE_ASSET_MISSING"
REASON_FEE_TRADE_ID_MISSING = "FEE_TRADE_ID_MISSING"
REASON_DECLARED_RATE_IS_NOT_FEE = "DECLARED_FEE_RATE_IS_NOT_FEE_PROVENANCE"

REASON_FUNDING_ADAPTER_UNAVAILABLE = "FUNDING_ADAPTER_UNAVAILABLE"
REASON_FUNDING_COVERAGE_INCOMPLETE = "FUNDING_COVERAGE_INCOMPLETE"
REASON_FUNDING_ACCOUNT_SCOPE_MISMATCH = "FUNDING_ACCOUNT_SCOPE_MISMATCH"
REASON_FUNDING_ACCOUNT_SCOPE_MISSING = "FUNDING_ACCOUNT_SCOPE_MISSING"
REASON_FUNDING_RATE_IS_NOT_REALIZED = "FUNDING_RATE_IS_NOT_REALIZED"
REASON_FUNDING_EVIDENCE_NOT_ACCOUNT_STATEMENT = "FUNDING_EVIDENCE_NOT_ACCOUNT_STATEMENT"

REASON_POSITION_QUERY_UNAVAILABLE = "POSITION_QUERY_UNAVAILABLE"
REASON_POSITION_QUERY_FAILED = "POSITION_QUERY_FAILED"
REASON_POSITION_ROW_MALFORMED = "POSITION_ROW_MALFORMED"
REASON_POSITION_QUANTITY_UNKNOWN = "POSITION_QUANTITY_UNKNOWN"
REASON_POSITION_NOT_FLAT = "POSITION_NOT_FLAT"

REASON_FILL_ROW_MALFORMED = "EXECUTION_FILL_ROW_MALFORMED"
REASON_FILL_VENUE_TIMESTAMP_MISSING = "EXECUTION_FILL_VENUE_TIMESTAMP_MISSING"

#: The only fill provenance token that corroborates a stored fee value.
FEE_SOURCE_EXECUTION_TRUTH = "EXECUTION_TRUTH"


class FuturesProvenanceError(RuntimeError):
    """Fail-closed provenance error (never a fabricated value)."""


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise FuturesProvenanceError("FLOAT_NOT_ALLOWED")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FuturesProvenanceError("INVALID_DECIMAL") from exc
    if not result.is_finite():
        raise FuturesProvenanceError("DECIMAL_MUST_BE_FINITE")
    return result


# ---------------------------------------------------------------------------
# fee
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FeeProvenanceOutcome:
    """One fill's fee provenance, or exactly why it stays UNKNOWN."""

    status: str
    provenance: FeeProvenance | None = None
    reasons: tuple[str, ...] = ()
    version: str = FUTURES_PROVENANCE_VERSION

    @property
    def observed(self) -> bool:
        return self.status == FEE_STATUS_OBSERVED

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "provenance": (
                None
                if self.provenance is None
                else {
                    "amount": str(self.provenance.amount),
                    "asset": self.provenance.asset,
                    "trade_id": self.provenance.trade_id,
                    "classification": self.provenance.classification.value,
                    "source": self.provenance.source,
                }
            ),
            "reasons": list(self.reasons),
        }


def futures_fee_provenance(
    fill: TradeFill | None,
    *,
    declared_fee_rate: Decimal | None = None,
) -> FeeProvenanceOutcome:
    """Real-fill commission provenance; a declared rate can never substitute.

    ``declared_fee_rate`` exists only as an explicit refusal: passing a
    published maker/taker rate raises, so a caller cannot quietly turn an
    estimate into measured fee truth.
    """
    if declared_fee_rate is not None:
        raise FuturesProvenanceError(REASON_DECLARED_RATE_IS_NOT_FEE)
    if fill is None:
        return FeeProvenanceOutcome(
            status=FEE_STATUS_UNKNOWN, reasons=(REASON_FILL_MISSING,)
        )
    reasons: list[str] = []
    if fill.commission_amount is None:
        reasons.append(REASON_FEE_COMMISSION_MISSING)
    if not fill.commission_asset.strip():
        reasons.append(REASON_FEE_ASSET_MISSING)
    if not fill.fill_id.strip():
        reasons.append(REASON_FEE_TRADE_ID_MISSING)
    if reasons:
        return FeeProvenanceOutcome(
            status=FEE_STATUS_UNKNOWN, reasons=tuple(dict.fromkeys(reasons))
        )
    return FeeProvenanceOutcome(
        status=FEE_STATUS_OBSERVED,
        provenance=FeeProvenance(
            amount=fill.commission_amount,
            asset=fill.commission_asset,
            trade_id=fill.fill_id,
        ),
    )


# ---------------------------------------------------------------------------
# funding
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FundingProvenanceOutcome:
    """One lifecycle's realized-funding provenance (accounting truth only)."""

    status: str
    provenance: FundingProvenance | None = None
    reasons: tuple[str, ...] = ()
    version: str = FUTURES_PROVENANCE_VERSION

    @property
    def authoritative(self) -> bool:
        return self.status in (FUNDING_STATUS_REALIZED, FUNDING_STATUS_NONE_OBSERVED)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "provenance": (
                None
                if self.provenance is None
                else {
                    "status": self.provenance.status,
                    "amount_usdt": (
                        None
                        if self.provenance.amount_usdt is None
                        else str(self.provenance.amount_usdt)
                    ),
                    "event_ids": list(self.provenance.event_ids),
                    "classification": self.provenance.classification.value,
                    "source": self.provenance.source,
                }
            ),
            "reasons": list(self.reasons),
        }


def futures_funding_provenance(
    *,
    symbol: str,
    entry_ts_utc: str,
    exit_ts_utc: str,
    account_scope: str,
    adapter: Any | None = None,
    max_pages: int = 50,
    funding_rate: Decimal | None = None,
) -> FundingProvenanceOutcome:
    """Attribute realized funding to ``[entry, exit)`` or stay fail-closed.

    A market-data funding *rate* is accepted only as an explicit refusal path:
    passing one yields UNKNOWN, never realized funding. ``NONE_OBSERVED`` is
    only produced when the venue income window was proven complete.
    """
    if funding_rate is not None:
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_UNKNOWN,
            provenance=FundingProvenance.unknown(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
            reasons=(REASON_FUNDING_RATE_IS_NOT_REALIZED,),
        )
    scope = str(account_scope or "").strip()
    if not scope:
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_UNKNOWN,
            provenance=FundingProvenance.unknown(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
            reasons=(REASON_FUNDING_ACCOUNT_SCOPE_MISSING,),
        )
    if adapter is None or not getattr(adapter, "available", False):
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_UNKNOWN,
            provenance=FundingProvenance.unknown(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
            reasons=(REASON_FUNDING_ADAPTER_UNAVAILABLE,),
        )
    adapter_scope = str(getattr(adapter, "account_scope", "") or "")
    if adapter_scope and adapter_scope != scope:
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_UNKNOWN,
            provenance=FundingProvenance.unknown(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
            reasons=(REASON_FUNDING_ACCOUNT_SCOPE_MISMATCH,),
        )
    if not is_account_statement_adapter(adapter):
        # A fixture (or any adapter that cannot claim a venue account statement)
        # may never back a measurement-grade realized-funding attribution.
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_UNKNOWN,
            provenance=FundingProvenance.unknown(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
            reasons=(REASON_FUNDING_EVIDENCE_NOT_ACCOUNT_STATEMENT,),
        )
    # The live Binance adapter pages relative to a declared window; a fixture
    # adapter answers by cursor and has no window to set.
    setter = getattr(adapter, "set_query_window", None)
    if callable(setter):
        setter(start_utc=entry_ts_utc, end_utc=exit_ts_utc)
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=symbol, entry_ts_utc=entry_ts_utc, exit_ts_utc=exit_ts_utc,
        max_pages=max_pages,
    )
    if attribution.status == FUNDING_ZERO_ASSERTED:
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_NONE_OBSERVED,
            provenance=FundingProvenance.none_observed(
                entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
            ),
        )
    if attribution.status == FUNDING_ATTRIBUTED and attribution.amount_usdt is not None:
        return FundingProvenanceOutcome(
            status=FUNDING_STATUS_REALIZED,
            provenance=FundingProvenance.realized(
                entry_timestamp=entry_ts_utc,
                exit_timestamp=exit_ts_utc,
                amount_usdt=attribution.amount_usdt,
                event_ids=tuple(attribution.event_ids),
            ),
        )
    return FundingProvenanceOutcome(
        status=FUNDING_STATUS_UNKNOWN,
        provenance=FundingProvenance.unknown(
            entry_timestamp=entry_ts_utc, exit_timestamp=exit_ts_utc
        ),
        reasons=tuple(attribution.reasons) or (REASON_FUNDING_COVERAGE_INCOMPLETE,),
    )


def venue_income_evidence_class(adapter: Any | None) -> str:
    """Whether an adapter may claim account-statement evidence (fixtures never)."""
    if adapter is None:
        return ""
    evidence = getattr(adapter, "evidence_class", None)
    if callable(evidence):
        return str(evidence())
    return str(getattr(adapter, "evidence_class", "") or "")


def is_account_statement_adapter(adapter: Any | None) -> bool:
    return venue_income_evidence_class(adapter) == EVIDENCE_CLASS_ACCOUNT_STATEMENT


# ---------------------------------------------------------------------------
# HEDGE flat verification (read-only)
# ---------------------------------------------------------------------------


class FuturesPositionReader(Protocol):
    """Read-only position boundary; never a submission client."""

    def fetch_position(
        self, symbol: str, position_side: str
    ) -> Mapping[str, Any]:  # pragma: no cover - injected
        ...


@dataclass(frozen=True)
class FlatVerificationOutcome:
    """One HEDGE position-side flat check (UNKNOWN is not "flat")."""

    status: str
    verification: FlatVerification | None = None
    quantity: Decimal | None = None
    reasons: tuple[str, ...] = ()
    version: str = FUTURES_PROVENANCE_VERSION

    @property
    def flat(self) -> bool:
        return self.status == FLAT_STATUS_FLAT

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "quantity": None if self.quantity is None else str(self.quantity),
            "verification": (
                None
                if self.verification is None
                else {
                    "symbol": self.verification.symbol,
                    "position_side": self.verification.position_side,
                    "quantity": str(self.verification.quantity),
                    "is_flat": self.verification.is_flat,
                    "observed_at": self.verification.observed_at,
                }
            ),
            "reasons": list(self.reasons),
        }


def futures_hedge_flat_verification(
    reader: FuturesPositionReader | None,
    *,
    symbol: str,
    position_side: str,
    observed_at_utc: str,
) -> FlatVerificationOutcome:
    """Verify one HEDGE ``positionSide`` is flat; an unreadable one is UNKNOWN."""
    if reader is None:
        return FlatVerificationOutcome(
            status=FLAT_STATUS_UNKNOWN,
            reasons=(REASON_POSITION_QUERY_UNAVAILABLE,),
        )
    try:
        row = reader.fetch_position(symbol, position_side)
    except Exception:  # noqa: BLE001 - an unreadable position is never "flat"
        return FlatVerificationOutcome(
            status=FLAT_STATUS_UNKNOWN, reasons=(REASON_POSITION_QUERY_FAILED,)
        )
    if not isinstance(row, Mapping):
        return FlatVerificationOutcome(
            status=FLAT_STATUS_UNKNOWN, reasons=(REASON_POSITION_ROW_MALFORMED,)
        )
    raw = row.get("positionAmt", row.get("position_amt"))
    if raw in (None, ""):
        return FlatVerificationOutcome(
            status=FLAT_STATUS_UNKNOWN, reasons=(REASON_POSITION_QUANTITY_UNKNOWN,)
        )
    try:
        quantity = _decimal(raw)
    except FuturesProvenanceError:
        return FlatVerificationOutcome(
            status=FLAT_STATUS_UNKNOWN, reasons=(REASON_POSITION_QUANTITY_UNKNOWN,)
        )
    if quantity != 0:
        return FlatVerificationOutcome(
            status=FLAT_STATUS_NOT_FLAT,
            quantity=quantity,
            reasons=(REASON_POSITION_NOT_FLAT,),
        )
    return FlatVerificationOutcome(
        status=FLAT_STATUS_FLAT,
        quantity=Decimal("0"),
        verification=FlatVerification(
            symbol=symbol,
            position_side=position_side,
            quantity=Decimal("0"),
            is_flat=True,
            observed_at=observed_at_utc,
        ),
    )


# ---------------------------------------------------------------------------
# persisted execution_fills -> TradeFill, plus arrival-BBO binding
# ---------------------------------------------------------------------------


def trade_fill_from_execution_row(
    row: Mapping[str, Any],
    *,
    order_id: str,
    position_side: str,
    commission_asset: str = "",
) -> TradeFill:
    """Project one persisted ``execution_fills`` row into a measurement fill.

    The order id and the HEDGE position side are caller-declared bindings: the
    fill store carries neither, and a guess would corrupt reconciliation. The
    venue execution timestamp is required - the local persistence clock is
    never substituted. A fee value is carried only when its ``fee_source``
    corroborates it *and* the commission asset is declared.
    """
    if not isinstance(row, Mapping):
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    venue_trade_id = str(row.get("venue_trade_id") or "").strip()
    fill_id = venue_trade_id or str(row.get("fill_id") or "").strip()
    symbol = str(row.get("symbol") or "").replace("/", "").upper()
    side = str(row.get("side") or "").strip().upper()
    venue_filled_at = str(row.get("venue_filled_at") or "").strip()
    local_filled_at = str(row.get("filled_at") or "").strip()
    if not fill_id or not order_id.strip() or not local_filled_at:
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    if side not in ("BUY", "SELL"):
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    if position_side not in ("LONG", "SHORT"):
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    if not venue_filled_at:
        raise FuturesProvenanceError(REASON_FILL_VENUE_TIMESTAMP_MISSING)
    fee_value = row.get("fee_usdt")
    fee_source = str(row.get("fee_source") or "").strip().upper()
    # A value counts only when the venue provenance corroborates it AND the
    # commission asset is declared; otherwise the fee stays UNKNOWN (never 0).
    corroborated = (
        fee_value not in (None, "")
        and bool(commission_asset.strip())
        and fee_source == FEE_SOURCE_EXECUTION_TRUTH
    )
    commission_amount = _decimal(fee_value) if corroborated else None
    return TradeFill(
        fill_id=fill_id,
        order_id=order_id,
        symbol=symbol,
        side=side,
        position_side=position_side,
        quantity=_decimal(row.get("amount")),
        price=_decimal(row.get("price")),
        venue_timestamp=venue_filled_at,
        local_timestamp=local_filled_at,
        commission_amount=commission_amount,
        commission_asset=commission_asset.strip() if corroborated else "",
        arrival_bbo_observation_id=str(row.get("arrival_bbo_observation_id") or ""),
    )


#: Fields a Binance ``/fapi/v1/userTrades`` row must expose (observed venue schema,
#: incident-recorded 2026-09-25).  Kept as one explicit contract so a projection
#: mismatch can be detected *before* any real order is submitted.
VENUE_USER_TRADE_FIELDS: tuple[str, ...] = (
    "id",
    "orderId",
    "symbol",
    "side",
    "positionSide",
    "qty",
    "price",
    "time",
    "commission",
    "commissionAsset",
)


def _venue_row_fields(row: Mapping[str, Any]) -> dict[str, Any]:
    """Validate + extract one Binance userTrades row (fail-closed, no defaults)."""
    if not isinstance(row, Mapping):
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    commission = row.get("commission")
    asset = str(row.get("commissionAsset") or "").strip().upper()
    if commission in (None, "") or not asset:
        # a missing fee is never zero-filled
        raise FuturesProvenanceError("FEE_PROVENANCE_MISSING")
    if asset != "USDT":
        # no conversion, no default-to-zero: the existing fee contract is USDT-only
        raise FuturesProvenanceError("FEE_ASSET_CONVERSION_MISSING")
    try:
        time_ms = int(row.get("time"))
    except (TypeError, ValueError) as exc:
        raise FuturesProvenanceError(REASON_FILL_VENUE_TIMESTAMP_MISSING) from exc
    if time_ms <= 0:
        raise FuturesProvenanceError(REASON_FILL_VENUE_TIMESTAMP_MISSING)
    missing = [name for name in VENUE_USER_TRADE_FIELDS if row.get(name) in (None, "")]
    if missing:
        raise FuturesProvenanceError(
            f"{REASON_FILL_ROW_MALFORMED}:{','.join(sorted(missing))}"
        )
    trade_id = str(row.get("id") or "").strip()
    order_id = str(row.get("orderId") or "").strip()
    symbol = str(row.get("symbol") or "").replace("/", "").upper()
    side = str(row.get("side") or "").strip().upper()
    position_side = str(row.get("positionSide") or "").strip().upper()
    if not trade_id or not order_id or not symbol:
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    if side not in ("BUY", "SELL") or position_side not in ("LONG", "SHORT"):
        raise FuturesProvenanceError(REASON_FILL_ROW_MALFORMED)
    raw_qty, raw_price = row.get("qty"), row.get("price")
    return {
        "fill_id": trade_id,
        "order_id": order_id,
        "symbol": symbol,
        "side": side,
        "position_side": position_side,
        "quantity": _decimal(raw_qty),
        "price": _decimal(raw_price),
        "time_ms": time_ms,
        "commission_amount": _decimal(commission),
        "commission_asset": asset,
    }


def validate_venue_row_schema(row: Mapping[str, Any]) -> dict[str, Any]:
    """Schema-only projection check (no local timestamp needed, no TradeFill built).

    Used as a pre-order guard: it proves the runner's projection accepts the venue
    row schema actually returned by ``/fapi/v1/userTrades``.
    """
    return _venue_row_fields(row)


def trade_fill_from_venue_row(
    row: Mapping[str, Any],
    *,
    local_received_at: str,
) -> TradeFill:
    """Project a real Binance userTrades row into the canonical :class:`TradeFill`.

    ``local_received_at`` is the time this process actually received the venue row;
    it is never substituted by a later call time, and the venue timestamp is the
    exchange ``time`` field (ms) canonicalised to UTC ISO-8601.
    """
    fields = _venue_row_fields(row)
    received = str(local_received_at or "").strip()
    if not received:
        raise FuturesProvenanceError("LOCAL_RECEIVE_TIMESTAMP_REQUIRED")
    venue_ts = datetime.fromtimestamp(
        fields["time_ms"] / 1000.0, tz=timezone.utc
    ).isoformat()
    return TradeFill(
        fill_id=fields["fill_id"],
        order_id=fields["order_id"],
        symbol=fields["symbol"],
        side=fields["side"],
        position_side=fields["position_side"],
        quantity=fields["quantity"],
        price=fields["price"],
        venue_timestamp=canonical_timestamp(venue_ts),
        local_timestamp=canonical_timestamp(received),
        commission_amount=fields["commission_amount"],
        commission_asset=fields["commission_asset"],
    )


def canonical_slippage_bps(slippage_bps: Decimal) -> Decimal:
    """bm-economic-edge-roundtrip-v1 canonical slippage (bps).

    Human Decision 2026-09-26 (Measurement Plane): the raw arrival-BBO/fill-derived
    bps is quantized at ``1e-6`` with ``ROUND_HALF_EVEN`` — the same quantum the
    existing ``net_bps`` formula already uses — before it is converted to USDT.
    The raw value is never modified; it stays at full precision in the append-only
    measurement evidence.
    """
    return Decimal(slippage_bps).quantize(SLIPPAGE_BPS_QUANTUM, rounding=ROUND_HALF_EVEN)


def canonical_slippage_usdt(
    *, slippage_bps: Decimal, entry_notional: Decimal
) -> Decimal:
    """Canonical USDT slippage from a (possibly raw) bps figure.

    Deterministic and reproducible from raw evidence: the bps is recovered from the
    USDT figure at call sites that only have raw USDT, quantized by
    :func:`canonical_slippage_bps`, then converted at the entry notional.
    """
    canonical = canonical_slippage_bps(slippage_bps)
    return canonical / Decimal("10000") * Decimal(entry_notional)


def bind_trade_fill_arrival(
    fill: TradeFill,
    *,
    store: Any | None,
    leg_role: str,
    arrival_ts_utc: str,
    entry_notional: Decimal | None,
    venue: str = BBO_VENUE,
    max_staleness_ms: int = MAX_STALENESS_MS,
) -> TradeFill:
    """Bind the arrival-BBO observation (local-receive clock, B3) to one fill.

    A missing/stale/future observation leaves the binding column empty, so the
    downstream COMPLETE gate fails closed instead of accepting a guess.

    ponytail: the B3 lookup scans the arrival observations in Python; a bounded
    measurement (few fills, one capture window) does not need an index - switch
    to the SQL ``lookup_at_or_before`` form if a long capture window ever makes
    this measurable.
    """
    if str(leg_role).upper() not in (LEG_ENTRY, LEG_EXIT):
        raise FuturesProvenanceError("LEG_ROLE_INVALID")
    if not str(arrival_ts_utc).strip():
        return fill
    result: SlippageResult = bind_fill_arrival_by_receive_time(
        store,
        fill_id=fill.fill_id,
        symbol=fill.symbol,
        venue=venue,
        side="long" if fill.position_side == "LONG" else "short",
        leg_role=str(leg_role).upper(),
        fill_time_utc=arrival_ts_utc,
        fill_price=fill.price,
        max_staleness_ms=max_staleness_ms,
    )
    if result.status != STATUS_ATTRIBUTED or result.slippage_bps is None:
        return fill
    slippage_usdt = slippage_bps_to_usdt(
        slippage_bps=canonical_slippage_bps(result.slippage_bps),
        entry_notional=entry_notional,
    )
    if slippage_usdt is None:
        return fill
    return fill.model_copy(
        update={
            "arrival_bbo_observation_id": result.observation_id,
            "arrival_slippage_usdt": slippage_usdt,
        }
    )


@dataclass(frozen=True)
class ProvenanceBundle:
    """The four provenance legs of one bounded Futures measurement."""

    fee_entry: FeeProvenanceOutcome
    fee_exit: FeeProvenanceOutcome
    funding: FundingProvenanceOutcome
    flat: FlatVerificationOutcome
    reasons: tuple[str, ...] = field(default=())

    @property
    def complete(self) -> bool:
        return (
            self.fee_entry.observed
            and self.fee_exit.observed
            and self.funding.authoritative
            and self.flat.flat
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": FUTURES_PROVENANCE_VERSION,
            "complete": self.complete,
            "fee_entry": self.fee_entry.to_payload(),
            "fee_exit": self.fee_exit.to_payload(),
            "funding": self.funding.to_payload(),
            "flat": self.flat.to_payload(),
            "reasons": list(self.reasons),
        }


def provenance_bundle(
    *,
    entry: TradeFill | None,
    exit: TradeFill | None,
    funding: FundingProvenanceOutcome,
    flat: FlatVerificationOutcome,
) -> ProvenanceBundle:
    """Collect the measurement provenance legs (fail-closed, read-only)."""
    fee_entry = futures_fee_provenance(entry)
    fee_exit = futures_fee_provenance(exit)
    reasons: list[str] = []
    if not fee_entry.observed:
        reasons.extend(f"ENTRY:{item}" for item in fee_entry.reasons)
    if not fee_exit.observed:
        reasons.extend(f"EXIT:{item}" for item in fee_exit.reasons)
    if not funding.authoritative:
        reasons.extend(f"FUNDING:{item}" for item in funding.reasons)
    if not flat.flat:
        reasons.extend(f"FLAT:{item}" for item in flat.reasons)
    return ProvenanceBundle(
        fee_entry=fee_entry,
        fee_exit=fee_exit,
        funding=funding,
        flat=flat,
        reasons=tuple(dict.fromkeys(reasons)),
    )
