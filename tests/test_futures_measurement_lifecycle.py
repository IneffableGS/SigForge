"""Futures measurement lifecycle wiring: fail-closed assembly of one sample."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.futures_measurement_lifecycle import (
    FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED,
    DECLARED_PROTOCOL_METADATA,
    REASON_AUTHORIZATION_FINGERPRINT_MISMATCH,
    REASON_AUTHORIZATION_MISSING,
    REASON_AUTHORIZATION_NOT_APPROVED,
    REASON_ACCOUNT_SCOPE_UNPROVEN,
    REASON_IDENTITY_MISSING,
    REASON_PROTOCOL_MISMATCH,
    REASON_PROTOCOL_UNOBSERVED,
    STATUS_BLOCKED,
    STATUS_COMPLETE,
    FuturesMeasurementAuthorization,
    FuturesMeasurementLifecycle,
    FuturesMeasurementLifecycleError,
    authorization_fingerprint,
    futures_measurement_lifecycle,
)
from sigforge.application.futures_measurement_runtime import (
    REAL_MEASUREMENT_NOT_AUTHORIZED,
    FuturesMeasurementRuntime,
    FuturesMeasurementRuntimeError,
)
from sigforge.application.futures_account_scope import account_scope_evidence
from sigforge.contracts.futures_measurement import (
    FlatVerification,
    FundingProvenance,
    MeasurementIdentity,
    TradeFill,
    VenueFilter,
)

ENTRY_TS = "2026-09-23T00:00:00Z"
EXIT_TS = "2026-09-23T00:05:00Z"
HEX64 = "c" * 64


def _runtime(*, authorized: bool = False) -> FuturesMeasurementRuntime:
    return FuturesMeasurementRuntime(
        filters={
            "BTCUSDT": VenueFilter(
                symbol="BTCUSDT",
                min_notional=Decimal("50"),
                min_qty=Decimal("0.001"),
                qty_step=Decimal("0.001"),
            )
        },
        real_measurement_authorized=authorized,
    )


def _identity() -> MeasurementIdentity:
    return MeasurementIdentity(
        research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
        lock_sha256=HEX64,
        dataset_identity_fingerprint="d" * 64,
        hypothesis_identity_fingerprint="e" * 64,
    )


def _fill(*, fill_id: str, side: str, price: str, bbo: str = "obs-1") -> TradeFill:
    return TradeFill(
        fill_id=fill_id,
        order_id=f"order-{fill_id}",
        symbol="BTCUSDT",
        side=side,
        position_side="LONG",
        quantity=Decimal("0.001"),
        price=Decimal(price),
        venue_timestamp=ENTRY_TS if side == "BUY" else EXIT_TS,
        local_timestamp=ENTRY_TS if side == "BUY" else EXIT_TS,
        commission_amount=Decimal("0.025"),
        commission_asset="USDT",
        arrival_bbo_observation_id=bbo,
        arrival_slippage_usdt=Decimal("0.01"),
    )


def _funding() -> FundingProvenance:
    return FundingProvenance.none_observed(
        entry_timestamp=ENTRY_TS, exit_timestamp=EXIT_TS
    )


def _flat() -> FlatVerification:
    return FlatVerification(
        symbol="BTCUSDT",
        position_side="LONG",
        quantity=Decimal("0"),
        is_flat=True,
        observed_at=EXIT_TS,
    )


def _record(**overrides) -> dict:
    record = {
        "authorization_id": "BM-AUTH-2",
        "research_unit_ref": "BM-EDGE-FUTURES-ROUNDTRIP-1",
        "procedure_identity": "bm-economic-edge-roundtrip-v1",
        "maximum_notional": Decimal("50"),
        "maximum_capital": Decimal("300"),
        "window_start_utc": ENTRY_TS,
        "window_end_utc": "2026-11-06T00:00:00Z",
        "symbol_allowlist": ("BTCUSDT", "ETHUSDT"),
        "approved_by": "human",
        "approved_at_utc": "2026-09-23T00:00:00Z",
    }
    record.update(overrides)
    record["authorization_fingerprint"] = authorization_fingerprint(record)
    return record


def _facts(**overrides) -> dict:
    facts = {
        "environment": "MAINNET",
        "credential_fingerprint": "fp",
        "futures_permission": True,
        "can_trade": True,
        "wallet_usdt": "120",
        "available_margin_usdt": "120",
        "position_mode": "HEDGE",
        "margin_mode": "CROSS",
        "leverage": 20,
    }
    facts.update(overrides)
    return facts


# ---------------------------------------------------------------------------
# fail-closed defaults
# ---------------------------------------------------------------------------


def test_no_authorization_blocks_the_measurement() -> None:
    lifecycle = FuturesMeasurementLifecycle(runtime=_runtime())
    assert lifecycle.blockers() == (
        REASON_AUTHORIZATION_MISSING,
        REASON_IDENTITY_MISSING,
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert outcome.sample is None
    assert outcome.complete is False


def test_the_authorization_gate_constant_is_open_after_bm_auth_2() -> None:
    assert FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED is True


def test_approval_fields_alone_cannot_authorize_when_the_gate_is_closed(
    monkeypatch,
) -> None:
    """Approval fields alone are not an authorization while the Gate is shut."""
    monkeypatch.setattr(
        "sigforge.application.futures_measurement_lifecycle"
        ".FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED",
        False,
    )
    with pytest.raises(FuturesMeasurementLifecycleError, match=REASON_AUTHORIZATION_NOT_APPROVED):
        FuturesMeasurementAuthorization.from_approved_record(_record())


def test_record_without_a_human_approval_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.application.futures_measurement_lifecycle"
        ".FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED",
        True,
    )
    record = _record(approved_by="", approved_at_utc="")
    with pytest.raises(FuturesMeasurementLifecycleError, match=REASON_AUTHORIZATION_NOT_APPROVED):
        FuturesMeasurementAuthorization.from_approved_record(record)


def test_incomplete_record_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.application.futures_measurement_lifecycle"
        ".FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED",
        True,
    )
    record = _record()
    del record["procedure_identity"]
    with pytest.raises(FuturesMeasurementLifecycleError, match=REASON_AUTHORIZATION_MISSING):
        FuturesMeasurementAuthorization.from_approved_record(record)


# ---------------------------------------------------------------------------
# post-gate behaviour (the gate constant is simulated open)
# ---------------------------------------------------------------------------


@pytest.fixture()
def open_gate(monkeypatch):
    monkeypatch.setattr(
        "sigforge.application.futures_measurement_lifecycle"
        ".FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED",
        True,
    )
    return _record()


def test_complete_sample_requires_every_provenance_leg(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_COMPLETE
    assert outcome.sample is not None
    assert outcome.sample.state == "COMPLETE"
    assert outcome.sample.net_bps is not None


def test_sample_is_not_certification_ready_without_a_proven_account_scope(
    open_gate,
) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.complete is True
    assert outcome.certification_ready is False
    assert REASON_ACCOUNT_SCOPE_UNPROVEN in outcome.reasons


def test_missing_arrival_bbo_blocks_the_sample(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000", bbo=""),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert "ARRIVAL_BBO_MISSING" in outcome.reasons[0]


def test_unknown_funding_blocks_the_sample(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=FundingProvenance.unknown(
            entry_timestamp=ENTRY_TS, exit_timestamp=EXIT_TS
        ),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert "FUNDING_PROVENANCE_UNKNOWN" in outcome.reasons[0]


def test_missing_flat_verification_blocks_the_sample(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=None,
    )
    assert outcome.status == STATUS_BLOCKED
    assert "POSITION_FLAT_VERIFICATION_MISSING" in outcome.reasons[0]


def test_symbol_outside_the_authorization_is_blocked(open_gate) -> None:
    record = dict(open_gate)
    record["symbol_allowlist"] = ("ETHUSDT",)
    record["authorization_fingerprint"] = authorization_fingerprint(record)
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(record),
        identity=_identity(),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert outcome.reasons[0].startswith("FUTURES_SYMBOL_NOT_AUTHORIZED")


def test_notional_above_the_authorized_maximum_is_blocked(open_gate) -> None:
    record = dict(open_gate)
    record["maximum_notional"] = Decimal("10")
    record["authorization_fingerprint"] = authorization_fingerprint(record)
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(record),
        identity=_identity(),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert outcome.reasons[0].startswith("FUTURES_NOTIONAL_LIMIT_EXCEEDED")


def test_tampered_authorization_fingerprint_is_blocked(open_gate) -> None:
    record = dict(open_gate)
    record["maximum_notional"] = Decimal("999")
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(record),
        identity=_identity(),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert REASON_AUTHORIZATION_FINGERPRINT_MISMATCH in outcome.reasons


def test_sequence_requires_a_complete_sample(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(runtime=_runtime())
    with pytest.raises(FuturesMeasurementRuntimeError, match="NO_COMPLETE_SAMPLE"):
        lifecycle.to_sequence(samples=(), research_run_id=HEX64)


def test_sequence_is_built_from_complete_samples_only(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts()),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    sequence = lifecycle.to_sequence(
        samples=[outcome.sample], research_run_id=HEX64  # type: ignore[list-item]
    )
    assert sequence.blocked is False


# ---------------------------------------------------------------------------
# declared protocol metadata (fail-closed)
# ---------------------------------------------------------------------------


def test_declared_protocol_metadata_is_fixed() -> None:
    assert DECLARED_PROTOCOL_METADATA == {
        "leverage": 20,
        "margin_mode": "CROSS",
        "position_mode": "HEDGE",
    }


def test_unobserved_protocol_metadata_blocks_the_sample(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(
            facts=_facts(position_mode=None, margin_mode=None, leverage=None)
        ),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert outcome.sample is None
    for field in DECLARED_PROTOCOL_METADATA:
        assert f"{REASON_PROTOCOL_UNOBSERVED}:{field}" in outcome.reasons


def test_protocol_metadata_mismatch_is_fail_closed(open_gate) -> None:
    lifecycle = FuturesMeasurementLifecycle(
        runtime=_runtime(),
        authorization=FuturesMeasurementAuthorization.from_approved_record(open_gate),
        identity=_identity(),
        scope_evidence=account_scope_evidence(facts=_facts(leverage=10)),
    )
    outcome = lifecycle.evaluate(
        entry=_fill(fill_id="entry", side="BUY", price="50000"),
        exit=_fill(fill_id="exit", side="SELL", price="50100"),
        funding=_funding(),
        flat=_flat(),
    )
    assert outcome.status == STATUS_BLOCKED
    assert outcome.sample is None
    assert any(
        reason.startswith(f"{REASON_PROTOCOL_MISMATCH}:leverage:")
        for reason in outcome.reasons
    )


# ---------------------------------------------------------------------------
# submission stays refused
# ---------------------------------------------------------------------------


def test_live_submission_is_refused_without_real_measurement_authorization() -> None:
    lifecycle = FuturesMeasurementLifecycle(runtime=_runtime())
    with pytest.raises(FuturesMeasurementRuntimeError, match=REAL_MEASUREMENT_NOT_AUTHORIZED):
        lifecycle.submit_entry({"symbol": "BTCUSDT"})


def test_even_an_authorized_runtime_still_needs_an_exchange_client() -> None:
    lifecycle = FuturesMeasurementLifecycle(runtime=_runtime(authorized=True))
    with pytest.raises(FuturesMeasurementRuntimeError, match="EXCHANGE_CLIENT_REQUIRED"):
        lifecycle.submit_entry({"symbol": "BTCUSDT"})


def test_factory_never_authorizes_by_itself() -> None:
    lifecycle = futures_measurement_lifecycle(runtime=_runtime())
    assert lifecycle.authorization is None
    assert lifecycle.to_payload()["blockers"] == [
        REASON_AUTHORIZATION_MISSING,
        REASON_IDENTITY_MISSING,
    ]
