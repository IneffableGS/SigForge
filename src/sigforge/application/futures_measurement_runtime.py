"""Measurement-only Binance USDⓈ-M runtime primitives.

This module is deliberately outside ``layer5_execution``.  It validates and
reconciles injected facts; it does not create a production strategy, toggle
eligibility, or connect to Binance by itself.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Protocol

from sigforge.application.economic_lifecycle import (
    RealFill,
    SampleBinding,
    build_sample_from_fills,
)
from sigforge.application.futures_provenance import futures_fee_provenance
from sigforge.contracts.canonical_sequence import (
    CanonicalSequence,
    EventPartitionProof,
    build_canonical_sequence,
)
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.futures_measurement import (
    AccountSnapshot,
    FillReconciliation,
    FlatVerification,
    FundingProvenance,
    FuturesScope,
    HedgeExitRequest,
    MeasurementIdentity,
    OrderAcknowledgement,
    OrderSubmission,
    ProvenanceClass,
    ProvenanceFact,
    TradeFill,
    VenueFilter,
    FeeProvenance,
)

ARRIVAL_BBO_EXECUTION_PATH = "BLOCKED_BY_FROZEN_ZONE"
REAL_MEASUREMENT_NOT_AUTHORIZED = "REAL_MEASUREMENT_NOT_AUTHORIZED"


class FuturesExchangeClient(Protocol):
    """Injected client boundary; no concrete network client is constructed."""

    def submit_entry(self, payload: Mapping[str, Any]) -> Any:  # pragma: no cover
        ...


class FuturesMeasurementRuntimeError(RuntimeError):
    """Fail-closed measurement runtime error."""


def hedge_close_side(position_side: str) -> str:
    """The one close side for a HEDGE ``positionSide`` (single source of truth).

    Shared by the normal exit and the post-entry protective flatten so both
    close the same way; a position side outside LONG/SHORT has no close side.
    """
    side = str(position_side).strip().upper()
    if side == "LONG":
        return "SELL"
    if side == "SHORT":
        return "BUY"
    raise FuturesMeasurementRuntimeError(f"HEDGE_POSITION_SIDE_INVALID:{side}")


class FuturesMeasurementRuntime:
    """Pure validation/reconciliation facade for one bounded measurement."""

    def __init__(
        self,
        *,
        filters: Mapping[str, VenueFilter],
        scope: FuturesScope | None = None,
        exchange_client: FuturesExchangeClient | None = None,
        real_measurement_authorized: bool = False,
    ) -> None:
        self.scope = scope or FuturesScope()
        self.filters = {
            str(symbol).upper().replace("/", ""): venue_filter
            for symbol, venue_filter in filters.items()
        }
        self.exchange_client = exchange_client
        self.real_measurement_authorized = bool(real_measurement_authorized)
        self.production_strategy_touched = False
        self._seen_fill_ids: set[str] = set()

    def validate_notional(self, symbol: str, notional: Decimal) -> Decimal:
        venue_filter = self._filter(symbol)
        value = _decimal(notional)
        if value < venue_filter.min_notional:
            raise FuturesMeasurementRuntimeError(
                f"MIN_NOTIONAL:{venue_filter.symbol}:{value}<"
                f"{venue_filter.min_notional}"
            )
        return value

    def validate_order(
        self, *, symbol: str, quantity: Decimal, notional: Decimal
    ) -> None:
        venue_filter = self._filter(symbol)
        quantity = _decimal(quantity)
        notional = self.validate_notional(symbol, notional)
        if not venue_filter.accepts(quantity=quantity, notional=notional):
            raise FuturesMeasurementRuntimeError(
                f"VENUE_FILTER_REJECTED:{venue_filter.symbol}"
            )

    def reconcile_account(self, facts: Mapping[str, Any]) -> AccountSnapshot:
        """Create a secret-free account snapshot; absent scope stays UNKNOWN."""
        account_scope = facts.get("account_scope")
        scope_fact = (
            ProvenanceFact.unknown(source="account_scope_declaration")
            if account_scope in (None, "")
            else ProvenanceFact(
                value=str(account_scope),
                classification=ProvenanceClass.OBSERVED,
                source="binance_futures_account",
            )
        )
        return AccountSnapshot(
            environment=str(facts.get("environment") or "UNKNOWN"),
            account_scope=scope_fact,
            credential_fingerprint=str(facts.get("credential_fingerprint") or ""),
            futures_permission=bool(facts.get("futures_permission", False)),
            can_trade=bool(facts.get("can_trade", False)),
            wallet_usdt=facts.get("wallet_usdt", Decimal("0")),
            available_margin_usdt=facts.get("available_margin_usdt", Decimal("0")),
            position_mode=ProvenanceFact(
                value=str(facts["position_mode"]),
                classification=ProvenanceClass.OBSERVED,
                source="binance_futures_account",
            )
            if facts.get("position_mode")
            else ProvenanceFact.unknown(source="binance_futures_account"),
            margin_mode=ProvenanceFact(
                value=str(facts["margin_mode"]),
                classification=ProvenanceClass.OBSERVED,
                source="binance_futures_account",
            )
            if facts.get("margin_mode")
            else ProvenanceFact.unknown(source="binance_futures_account"),
        )

    def build_normal_exit(self, entry: TradeFill) -> HedgeExitRequest:
        return HedgeExitRequest(
            symbol=entry.symbol,
            side=hedge_close_side(entry.position_side),
            position_side=entry.position_side,
            quantity=entry.quantity,
            reduce_only_semantics=True,
        )

    def reconcile_fill(
        self,
        submission: OrderSubmission,
        acknowledgement: OrderAcknowledgement,
        fill: TradeFill,
    ) -> FillReconciliation:
        if acknowledgement.client_order_id != submission.client_order_id:
            raise FuturesMeasurementRuntimeError("ACK_CLIENT_ORDER_MISMATCH")
        checks = (
            (fill.order_id == acknowledgement.exchange_order_id, "FILL_ORDER_MISMATCH"),
            (fill.symbol == submission.symbol, "FILL_SYMBOL_MISMATCH"),
            (fill.side == submission.side, "FILL_SIDE_MISMATCH"),
            (fill.position_side == submission.position_side, "FILL_POSITION_SIDE_MISMATCH"),
            (fill.quantity == submission.quantity, "FILL_QUANTITY_MISMATCH"),
        )
        for ok, reason in checks:
            if not ok:
                raise FuturesMeasurementRuntimeError(reason)
        if fill.fill_id in self._seen_fill_ids:
            raise FuturesMeasurementRuntimeError("DUPLICATE_FILL")
        self._seen_fill_ids.add(fill.fill_id)
        return FillReconciliation(ok=True, fill_id=fill.fill_id)

    def reconcile_fee(self, fill: TradeFill) -> FeeProvenance:
        """Real-fill commission only; a declared rate is never fee provenance."""
        outcome = futures_fee_provenance(fill)
        if not outcome.observed or outcome.provenance is None:
            raise FuturesMeasurementRuntimeError(
                "FEE_PROVENANCE_MISSING:" + ",".join(outcome.reasons)
            )
        return outcome.provenance

    def verify_flat(self, flat: FlatVerification) -> None:
        if not flat.is_flat or flat.quantity != 0:
            raise FuturesMeasurementRuntimeError("POSITION_NOT_FLAT")

    def submit_entry(self, payload: Mapping[str, Any]) -> Any:
        if not self.real_measurement_authorized:
            raise FuturesMeasurementRuntimeError(REAL_MEASUREMENT_NOT_AUTHORIZED)
        if self.exchange_client is None:
            raise FuturesMeasurementRuntimeError("EXCHANGE_CLIENT_REQUIRED")
        return self.exchange_client.submit_entry(payload)

    def build_complete_sample(
        self,
        *,
        entry: TradeFill,
        exit: TradeFill,
        funding: FundingProvenance,
        flat: FlatVerification | None = None,
        identity: Mapping[str, str],
    ) -> EconomicSample:
        if not entry.fill_id or not exit.fill_id:
            raise FuturesMeasurementRuntimeError("FILL_PROVENANCE_MISSING")
        if entry.symbol != exit.symbol or entry.position_side != exit.position_side:
            raise FuturesMeasurementRuntimeError("FILL_IDENTITY_MISMATCH")
        expected_entry_side = "BUY" if entry.position_side == "LONG" else "SELL"
        expected_exit_side = "SELL" if entry.position_side == "LONG" else "BUY"
        if entry.side != expected_entry_side or exit.side != expected_exit_side:
            raise FuturesMeasurementRuntimeError("HEDGE_SIDE_MAPPING_MISMATCH")
        if entry.quantity != exit.quantity:
            raise FuturesMeasurementRuntimeError("PARTIAL_INCOMPLETE_EXIT")
        if (
            not entry.arrival_bbo_observation_id
            or not exit.arrival_bbo_observation_id
            or entry.arrival_slippage_usdt is None
            or exit.arrival_slippage_usdt is None
        ):
            raise FuturesMeasurementRuntimeError("ARRIVAL_BBO_MISSING")
        self.reconcile_fee(entry)
        self.reconcile_fee(exit)
        if funding.status == "UNKNOWN" or funding.classification == ProvenanceClass.UNKNOWN:
            raise FuturesMeasurementRuntimeError("FUNDING_PROVENANCE_UNKNOWN")
        if funding.amount_usdt is None:
            raise FuturesMeasurementRuntimeError("FUNDING_PROVENANCE_MISSING")
        if flat is None:
            raise FuturesMeasurementRuntimeError("POSITION_FLAT_VERIFICATION_MISSING")
        self.verify_flat(flat)
        try:
            identity_model = MeasurementIdentity.model_validate(identity)
            binding = SampleBinding(
                research_unit_ref=identity_model.research_unit_ref,
                lock_sha256=identity_model.lock_sha256,
                dataset_identity_fingerprint=identity_model.dataset_identity_fingerprint,
                hypothesis_identity_fingerprint=identity_model.hypothesis_identity_fingerprint,
            )
        except (KeyError, ValueError) as exc:
            raise FuturesMeasurementRuntimeError("IDENTITY_PROVENANCE_MISSING") from exc
        sample = build_sample_from_fills(
            entry_fills=(self._real_fill(entry),),
            exit_fills=(self._real_fill(exit),),
            binding=binding,
            slippage=entry.arrival_slippage_usdt + exit.arrival_slippage_usdt,
            funding=funding.amount_usdt,
        )
        if sample.state != "COMPLETE":
            raise FuturesMeasurementRuntimeError(
                f"INCOMPLETE_SAMPLE:{sample.reason_code or sample.state}"
            )
        return sample

    def build_sequence(
        self, *, samples: Sequence[EconomicSample], research_run_id: str
    ) -> CanonicalSequence:
        if not samples:
            raise FuturesMeasurementRuntimeError("NO_COMPLETE_SAMPLE")
        if any(sample.state != "COMPLETE" for sample in samples):
            raise FuturesMeasurementRuntimeError("INCOMPLETE_SAMPLE")
        event_count = sum(
            1 + (1 if sample.exit_event is not None else 0) for sample in samples
        )
        sequence = build_canonical_sequence(
            research_run_id=research_run_id,
            samples=samples,
            event_partition_proof=EventPartitionProof(
                total_source_events=event_count,
                consumed_events=event_count,
                excluded_events=0,
            ),
        )
        if sequence.blocked:
            raise FuturesMeasurementRuntimeError(
                "CANONICAL_SEQUENCE_BLOCKED:" + ",".join(sequence.block_reasons)
            )
        return sequence

    def _filter(self, symbol: str) -> VenueFilter:
        key = str(symbol).upper().replace("/", "")
        try:
            return self.filters[key]
        except KeyError as exc:
            raise FuturesMeasurementRuntimeError(
                f"UNSUPPORTED_FUTURES_SYMBOL:{key}"
            ) from exc

    @staticmethod
    def _real_fill(fill: TradeFill) -> RealFill:
        if fill.commission_asset.upper() != "USDT":
            raise FuturesMeasurementRuntimeError("FEE_ASSET_CONVERSION_MISSING")
        return RealFill(
            fill_id=fill.fill_id,
            symbol=fill.symbol,
            side="buy" if fill.side == "BUY" else "sell",
            amount=fill.quantity,
            price=fill.price,
            filled_at=fill.venue_timestamp,
            fee_usdt=fill.commission_amount,
            venue_trade_id=fill.fill_id,
            venue_filled_at=fill.venue_timestamp,
            fee_source="REAL_EXCHANGE_FILL",
            arrival_bbo_observation_id=fill.arrival_bbo_observation_id,
            arrival_bbo_received_at=fill.local_timestamp,
            arrival_slippage_bps=None,
        )


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise FuturesMeasurementRuntimeError("FLOAT_NOT_ALLOWED")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except Exception as exc:  # noqa: BLE001
        raise FuturesMeasurementRuntimeError("INVALID_DECIMAL") from exc
    if not result.is_finite():
        raise FuturesMeasurementRuntimeError("DECIMAL_MUST_BE_FINITE")
    return result
