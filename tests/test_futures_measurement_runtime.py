from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.futures_measurement_runtime import (
    ARRIVAL_BBO_EXECUTION_PATH,
    FuturesMeasurementRuntime,
    FuturesMeasurementRuntimeError,
)
from sigforge.contracts.futures_measurement import (
    AccountSnapshot,
    FlatVerification,
    FundingProvenance,
    HedgeExitRequest,
    OrderAcknowledgement,
    OrderSubmission,
    ProvenanceClass,
    TradeFill,
    VenueFilter,
)


HEX64 = "a" * 64


def _runtime(*, authorized: bool = False) -> FuturesMeasurementRuntime:
    return FuturesMeasurementRuntime(
        filters={
            "BTCUSDT": VenueFilter(
                symbol="BTCUSDT",
                min_notional=Decimal("50"),
                min_qty=Decimal("0.001"),
                qty_step=Decimal("0.001"),
            ),
            "ETHUSDT": VenueFilter(
                symbol="ETHUSDT",
                min_notional=Decimal("20"),
                min_qty=Decimal("0.001"),
                qty_step=Decimal("0.001"),
            ),
        },
        real_measurement_authorized=authorized,
    )


def _entry() -> TradeFill:
    return TradeFill(
        fill_id="trade-entry",
        order_id="order-entry",
        symbol="BTCUSDT",
        side="BUY",
        position_side="LONG",
        quantity=Decimal("0.001"),
        price=Decimal("50000"),
        venue_timestamp="2026-09-23T00:00:01Z",
        local_timestamp="2026-09-23T00:00:01.001Z",
        commission_amount=Decimal("0.025"),
        commission_asset="USDT",
        arrival_bbo_observation_id="bbo-entry",
        arrival_slippage_usdt=Decimal("0"),
    )


def _exit() -> TradeFill:
    return TradeFill(
        fill_id="trade-exit",
        order_id="order-exit",
        symbol="BTCUSDT",
        side="SELL",
        position_side="LONG",
        quantity=Decimal("0.001"),
        price=Decimal("50100"),
        venue_timestamp="2026-09-23T00:01:01Z",
        local_timestamp="2026-09-23T00:01:01.001Z",
        commission_amount=Decimal("0.025"),
        commission_asset="USDT",
        arrival_bbo_observation_id="bbo-exit",
        arrival_slippage_usdt=Decimal("0"),
    )


def test_scope_rejects_btc_below_exchange_minimum() -> None:
    with pytest.raises(FuturesMeasurementRuntimeError, match="MIN_NOTIONAL"):
        _runtime().validate_notional("BTCUSDT", Decimal("49.99"))


def test_btc_filter_below_governed_floor_is_rejected() -> None:
    with pytest.raises(ValueError, match="BTCUSDT_MIN_NOTIONAL_BELOW_GOVERNED_FLOOR"):
        VenueFilter(
            symbol="BTCUSDT",
            min_notional=Decimal("49.99"),
            min_qty=Decimal("0.001"),
            qty_step=Decimal("0.001"),
        )


def test_scope_accepts_eth_at_exchange_minimum() -> None:
    assert _runtime().validate_notional("ETHUSDT", Decimal("20")) == Decimal("20")


def test_order_filter_checks_quantity_step_and_notional() -> None:
    _runtime().validate_order(
        symbol="ETHUSDT",
        quantity=Decimal("0.01"),
        notional=Decimal("20"),
    )
    with pytest.raises(FuturesMeasurementRuntimeError, match="VENUE_FILTER_REJECTED"):
        _runtime().validate_order(
            symbol="ETHUSDT",
            quantity=Decimal("0.0015"),
            notional=Decimal("20"),
        )


def test_account_reconciliation_keeps_scope_unknown_without_declaration() -> None:
    snapshot = _runtime().reconcile_account(
        {
            "environment": "MAINNET",
            "credential_fingerprint": "f" * 16,
            "futures_permission": True,
            "can_trade": True,
            "wallet_usdt": "120.04482161",
            "available_margin_usdt": "120.04482161",
            "position_mode": "HEDGE",
            "margin_mode": "CROSS",
        }
    )
    assert snapshot.account_scope.classification == ProvenanceClass.UNKNOWN
    assert snapshot.position_mode.value == "HEDGE"


def test_hedge_exit_maps_opposite_side_and_same_position_side() -> None:
    request = _runtime().build_normal_exit(_entry())
    assert request == HedgeExitRequest(
        symbol="BTCUSDT",
        side="SELL",
        position_side="LONG",
        quantity=Decimal("0.001"),
        reduce_only_semantics=True,
    )


def test_order_ack_fill_reconciliation_is_exact_and_deterministic() -> None:
    runtime = _runtime()
    submission = OrderSubmission(
        client_order_id="client-entry",
        symbol="BTCUSDT",
        side="BUY",
        position_side="LONG",
        quantity=Decimal("0.001"),
        submitted_at="2026-09-23T00:00:00Z",
    )
    acknowledgement = OrderAcknowledgement(
        client_order_id="client-entry",
        exchange_order_id="order-entry",
        acknowledged_at="2026-09-23T00:00:00.100Z",
    )
    result = runtime.reconcile_fill(submission, acknowledgement, _entry())
    assert result.ok is True
    assert result.fill_id == "trade-entry"


def test_duplicate_or_mismatched_fill_is_rejected() -> None:
    runtime = _runtime()
    submission = OrderSubmission(
        client_order_id="client-entry",
        symbol="BTCUSDT",
        side="BUY",
        position_side="LONG",
        quantity=Decimal("0.001"),
        submitted_at="2026-09-23T00:00:00Z",
    )
    acknowledgement = OrderAcknowledgement(
        client_order_id="client-entry",
        exchange_order_id="order-entry",
        acknowledged_at="2026-09-23T00:00:00.100Z",
    )
    with pytest.raises(FuturesMeasurementRuntimeError, match="FILL_ORDER_MISMATCH"):
        runtime.reconcile_fill(
            submission,
            acknowledgement,
            _entry().model_copy(update={"order_id": "other-order"}),
        )


def test_fee_requires_observed_commission_asset() -> None:
    with pytest.raises(FuturesMeasurementRuntimeError, match="FEE_PROVENANCE"):
        _runtime().reconcile_fee(_entry().model_copy(update={"commission_asset": ""}))


def test_funding_none_observed_is_distinct_from_unknown() -> None:
    none = FundingProvenance.none_observed(
        entry_timestamp="2026-09-23T00:00:01Z",
        exit_timestamp="2026-09-23T00:01:01Z",
    )
    assert none.status == "NONE_OBSERVED"
    assert none.classification == ProvenanceClass.OBSERVED
    unknown = FundingProvenance.unknown(
        entry_timestamp="2026-09-23T00:00:01Z",
        exit_timestamp="2026-09-23T00:01:01Z",
    )
    assert unknown.status == "UNKNOWN"
    assert unknown.classification == ProvenanceClass.UNKNOWN


def test_realized_funding_requires_event_identity() -> None:
    funding = FundingProvenance.realized(
        entry_timestamp="2026-09-23T00:00:01Z",
        exit_timestamp="2026-09-23T01:00:01Z",
        amount_usdt=Decimal("0.01"),
        event_ids=("income-1",),
    )
    assert funding.status == "REALIZED"
    assert funding.event_ids == ("income-1",)
    with pytest.raises(ValueError, match="REALIZED_FUNDING_REQUIRES_EVENT"):
        FundingProvenance.realized(
            entry_timestamp="2026-09-23T00:00:01Z",
            exit_timestamp="2026-09-23T01:00:01Z",
            amount_usdt=Decimal("0"),
            event_ids=(),
        )


def test_missing_bbo_rejects_sample() -> None:
    with pytest.raises(FuturesMeasurementRuntimeError, match="ARRIVAL_BBO"):
        _runtime().build_complete_sample(
            entry=_entry().model_copy(update={"arrival_bbo_observation_id": ""}),
            exit=_exit(),
            funding=FundingProvenance.none_observed(
                entry_timestamp="2026-09-23T00:00:01Z",
                exit_timestamp="2026-09-23T00:01:01Z",
            ),
            identity={
                "research_unit_ref": "FUTURES-RU-1",
                "lock_sha256": HEX64,
                "dataset_identity_fingerprint": HEX64,
                "hypothesis_identity_fingerprint": HEX64,
            },
        )


def test_unknown_funding_and_nonflat_exit_reject_sample() -> None:
    runtime = _runtime()
    with pytest.raises(FuturesMeasurementRuntimeError, match="FUNDING_PROVENANCE"):
        runtime.build_complete_sample(
            entry=_entry(),
            exit=_exit(),
            funding=FundingProvenance.unknown(
                entry_timestamp="2026-09-23T00:00:01Z",
                exit_timestamp="2026-09-23T00:01:01Z",
            ),
            flat=FlatVerification(
                symbol="BTCUSDT",
                position_side="LONG",
                quantity=Decimal("0.001"),
                is_flat=False,
                observed_at="2026-09-23T00:01:02Z",
            ),
            identity={
                "research_unit_ref": "FUTURES-RU-1",
                "lock_sha256": HEX64,
                "dataset_identity_fingerprint": HEX64,
                "hypothesis_identity_fingerprint": HEX64,
            },
        )


def test_complete_sample_requires_flat_and_complete_provenance() -> None:
    sample = _runtime().build_complete_sample(
        entry=_entry(),
        exit=_exit(),
        funding=FundingProvenance.none_observed(
            entry_timestamp="2026-09-23T00:00:01Z",
            exit_timestamp="2026-09-23T00:01:01Z",
        ),
        flat=FlatVerification(
            symbol="BTCUSDT",
            position_side="LONG",
            quantity=Decimal("0"),
            is_flat=True,
            observed_at="2026-09-23T00:01:02Z",
        ),
        identity={
            "research_unit_ref": "FUTURES-RU-1",
            "lock_sha256": HEX64,
            "dataset_identity_fingerprint": HEX64,
            "hypothesis_identity_fingerprint": HEX64,
        },
    )
    assert sample.state == "COMPLETE"
    assert sample.provenance == "REAL_EXCHANGE_FILL"


def test_zero_sample_does_not_create_sequence_and_complete_sample_does() -> None:
    runtime = _runtime()
    with pytest.raises(FuturesMeasurementRuntimeError, match="NO_COMPLETE_SAMPLE"):
        runtime.build_sequence(
            samples=(),
            research_run_id="c" * 64,
        )
    sample = runtime.build_complete_sample(
        entry=_entry(),
        exit=_exit(),
        funding=FundingProvenance.none_observed(
            entry_timestamp="2026-09-23T00:00:01Z",
            exit_timestamp="2026-09-23T00:01:01Z",
        ),
        flat=FlatVerification(
            symbol="BTCUSDT",
            position_side="LONG",
            quantity=Decimal("0"),
            is_flat=True,
            observed_at="2026-09-23T00:01:02Z",
        ),
        identity={
            "research_unit_ref": "FUTURES-RU-1",
            "lock_sha256": HEX64,
            "dataset_identity_fingerprint": HEX64,
            "hypothesis_identity_fingerprint": HEX64,
        },
    )
    sequence = runtime.build_sequence(samples=(sample,), research_run_id="c" * 64)
    assert sequence.complete_count == 1


def test_live_submission_is_fail_closed_and_strategy_is_not_imported() -> None:
    runtime = _runtime(authorized=False)
    with pytest.raises(
        FuturesMeasurementRuntimeError, match="REAL_MEASUREMENT_NOT_AUTHORIZED"
    ):
        runtime.submit_entry({"symbol": "BTCUSDT", "side": "BUY"})
    assert ARRIVAL_BBO_EXECUTION_PATH == "BLOCKED_BY_FROZEN_ZONE"
    assert runtime.production_strategy_touched is False


def test_contract_snapshots_keep_unknown_distinct() -> None:
    account = AccountSnapshot(
        environment="MAINNET",
        account_scope=None,
        credential_fingerprint="f" * 16,
        futures_permission=True,
        can_trade=True,
        wallet_usdt=Decimal("120.04482161"),
        available_margin_usdt=Decimal("120.04482161"),
    )
    assert account.account_scope.classification == ProvenanceClass.UNKNOWN
