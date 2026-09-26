"""Futures measurement provenance: account scope, fee, funding, flat, BBO."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.bbo_live_collector import SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM
from sigforge.application.bbo_truth import ArrivalBboObservation, ArrivalBboStore
from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    EVIDENCE_CLASS_FIXTURE,
    IncomePage,
    FixtureIncomeAdapter,
    VenueIncomeRecord,
)
from sigforge.application.futures_account_scope import (
    CANONICAL_ACCOUNT_SCOPE_APPROVED,
    REASON_ACCOUNT_SCOPE_BINDING_MISMATCH,
    REASON_ACCOUNT_SCOPE_NOT_CANONICAL,
    REASON_ACCOUNT_SNAPSHOT_INCOMPLETE,
    CanonicalAccountScopeBinding,
    FuturesAccountScopeError,
    account_scope_evidence,
)
from sigforge.application.futures_measurement_runtime import (
    FuturesMeasurementRuntime,
    FuturesMeasurementRuntimeError,
)
from sigforge.application.futures_provenance import (
    SLIPPAGE_BPS_QUANTUM,
    canonical_slippage_bps,
    canonical_slippage_usdt,
    FEE_STATUS_OBSERVED,
    FEE_STATUS_UNKNOWN,
    FLAT_STATUS_FLAT,
    FLAT_STATUS_NOT_FLAT,
    FLAT_STATUS_UNKNOWN,
    FUNDING_STATUS_NONE_OBSERVED,
    FUNDING_STATUS_REALIZED,
    FUNDING_STATUS_UNKNOWN,
    REASON_DECLARED_RATE_IS_NOT_FEE,
    REASON_FILL_VENUE_TIMESTAMP_MISSING,
    REASON_FUNDING_RATE_IS_NOT_REALIZED,
    FuturesProvenanceError,
    bind_trade_fill_arrival,
    futures_fee_provenance,
    futures_funding_provenance,
    futures_hedge_flat_verification,
    provenance_bundle,
    trade_fill_from_execution_row,
)
from sigforge.application.lifecycle_consumption import (
    ACCOUNT_SCOPE_PROVEN,
    ACCOUNT_SCOPE_UNPROVEN,
    account_scope_declaration,
)
from sigforge.contracts.futures_measurement import TradeFill, VenueFilter

ENTRY_TS = "2026-09-23T00:00:00Z"
EXIT_TS = "2026-09-23T00:05:00Z"
ACCOUNT_SCOPE = "acct-measurement-1"


# ---------------------------------------------------------------------------
# account scope
# ---------------------------------------------------------------------------


def _facts(**overrides) -> dict:
    facts = {
        "environment": "MAINNET",
        "credential_fingerprint": "feb7613d5785bd62",
        "futures_permission": True,
        "can_trade": True,
        "position_mode": "HEDGE",
        "margin_mode": "CROSS",
        "leverage": 20,
        "wallet_usdt": "120.04482161",
        "available_margin_usdt": "120.04482161",
        "observed_at_utc": "2026-09-23T00:00:00Z",
    }
    facts.update(overrides)
    return facts


def _binding(**overrides) -> CanonicalAccountScopeBinding:
    values = {
        "account_scope_ref": ACCOUNT_SCOPE,
        "credential_fingerprint": "feb7613d5785bd62",
        "approved_by": "human",
        "approved_at_utc": "2026-09-23T00:00:00Z",
        "binding_fingerprint": "b" * 64,
    }
    values.update(overrides)
    return CanonicalAccountScopeBinding(**values)


def test_account_scope_is_unproven_without_a_canonical_binding() -> None:
    evidence = account_scope_evidence(facts=_facts())
    assert evidence.proven is False
    assert REASON_ACCOUNT_SCOPE_NOT_CANONICAL in evidence.reasons
    assert evidence.to_account_scope().status == ACCOUNT_SCOPE_UNPROVEN
    assert evidence.to_payload()["status"] == ACCOUNT_SCOPE_UNPROVEN


def test_canonical_binding_cannot_prove_a_scope_by_itself() -> None:
    """Even with the gate open, facts without a binding stay UNPROVEN."""
    evidence = account_scope_evidence(facts=_facts())
    assert CANONICAL_ACCOUNT_SCOPE_APPROVED is True
    assert evidence.proven is False
    assert evidence.reasons == (
        "ACCOUNT_SCOPE_NOT_CANONICAL",
        "ACCOUNT_SCOPE_UNPROVEN",
    )


def test_canonical_binding_proves_scope_only_when_the_gate_is_open(monkeypatch) -> None:
    import sigforge.application.futures_account_scope as module

    monkeypatch.setattr(module, "CANONICAL_ACCOUNT_SCOPE_APPROVED", True)
    evidence = account_scope_evidence(facts=_facts(), canonical=_binding())
    assert evidence.proven is True
    assert evidence.to_account_scope().status == ACCOUNT_SCOPE_PROVEN
    assert evidence.to_account_scope().authority == ACCOUNT_SCOPE


def test_canonical_binding_must_match_the_observed_credential_fingerprint(
    monkeypatch,
) -> None:
    import sigforge.application.futures_account_scope as module

    monkeypatch.setattr(module, "CANONICAL_ACCOUNT_SCOPE_APPROVED", True)
    evidence = account_scope_evidence(
        facts=_facts(credential_fingerprint="0000deadbeef0000"),
        canonical=_binding(),
    )
    assert evidence.proven is False
    assert REASON_ACCOUNT_SCOPE_BINDING_MISMATCH in evidence.reasons


def test_unknown_balance_is_never_reported_as_zero() -> None:
    evidence = account_scope_evidence(facts=_facts(wallet_usdt=None))
    with pytest.raises(FuturesAccountScopeError, match=REASON_ACCOUNT_SNAPSHOT_INCOMPLETE):
        evidence.to_snapshot()
    assert evidence.to_payload()["facts"]["wallet_usdt"] is None


def test_snapshot_reports_observed_values_but_unknown_scope() -> None:
    snapshot = account_scope_evidence(facts=_facts()).to_snapshot()
    assert snapshot.wallet_usdt == Decimal("120.04482161")
    assert snapshot.can_trade is True
    assert snapshot.account_scope.classification.value == "UNKNOWN"


def test_existing_declaration_still_reports_unproven() -> None:
    assert account_scope_declaration().status == ACCOUNT_SCOPE_UNPROVEN


# ---------------------------------------------------------------------------
# fee
# ---------------------------------------------------------------------------


def _trade_fill(**overrides) -> TradeFill:
    values = {
        "fill_id": "trade-1",
        "order_id": "order-1",
        "symbol": "BTCUSDT",
        "side": "BUY",
        "position_side": "LONG",
        "quantity": Decimal("0.001"),
        "price": Decimal("50000"),
        "venue_timestamp": "2026-09-23T00:00:01Z",
        "local_timestamp": "2026-09-23T00:00:01.100Z",
        "commission_amount": Decimal("0.025"),
        "commission_asset": "USDT",
    }
    values.update(overrides)
    return TradeFill(**values)


def test_real_fill_commission_is_observed_fee_provenance() -> None:
    outcome = futures_fee_provenance(_trade_fill())
    assert outcome.observed is True
    assert outcome.provenance is not None
    assert outcome.provenance.amount == Decimal("0.025")
    assert outcome.provenance.asset == "USDT"
    assert outcome.provenance.trade_id == "trade-1"


def test_missing_commission_stays_unknown_and_is_never_zero() -> None:
    outcome = futures_fee_provenance(
        _trade_fill(commission_amount=None, commission_asset="")
    )
    assert outcome.status == FEE_STATUS_UNKNOWN
    assert outcome.provenance is None
    assert "FEE_COMMISSION_MISSING" in outcome.reasons
    assert "FEE_ASSET_MISSING" in outcome.reasons
    assert "FEE_TRADE_ID_MISSING" not in outcome.reasons


def test_no_fill_means_unknown_fee_provenance() -> None:
    outcome = futures_fee_provenance(None)
    assert outcome.status == FEE_STATUS_UNKNOWN
    assert outcome.provenance is None


def test_declared_rate_can_never_be_fee_provenance() -> None:
    with pytest.raises(FuturesProvenanceError, match=REASON_DECLARED_RATE_IS_NOT_FEE):
        futures_fee_provenance(_trade_fill(), declared_fee_rate=Decimal("0.0005"))


def test_runtime_fee_reconciliation_reuses_the_same_rule() -> None:
    runtime = FuturesMeasurementRuntime(filters=_filters())
    with pytest.raises(FuturesMeasurementRuntimeError, match="FEE_PROVENANCE_MISSING"):
        runtime.reconcile_fee(_trade_fill(commission_amount=None))


def _filters() -> dict[str, VenueFilter]:
    return {
        "BTCUSDT": VenueFilter(
            symbol="BTCUSDT",
            min_notional=Decimal("50"),
            min_qty=Decimal("0.001"),
            qty_step=Decimal("0.001"),
        )
    }


# ---------------------------------------------------------------------------
# funding
# ---------------------------------------------------------------------------


def _funding_adapter(
    *,
    records=(),
    scope: str = ACCOUNT_SCOPE,
    evidence_class: str = EVIDENCE_CLASS_ACCOUNT_STATEMENT,
) -> FixtureIncomeAdapter:
    """A fixture standing in for the live read-only income adapter.

    ``evidence_class`` defaults to the account-statement class the live adapter
    declares; the fixture class is used explicitly where the point is that a
    non-venue source cannot back measurement truth.
    """
    page = IncomePage(
        records=tuple(records),
        coverage_start_utc=ENTRY_TS,
        coverage_end_utc=EXIT_TS,
        has_more=False,
        source_ref=f"fixture:{scope}",
    )
    return FixtureIncomeAdapter(
        pages=(page,),
        source_ref=page.source_ref,
        account_scope=scope,
        evidence_class=evidence_class,
    )


def _income_record(amount: str, *, occurred: str = "2026-09-23T00:02:00Z") -> VenueIncomeRecord:
    return VenueIncomeRecord(
        event_id="income-1",
        venue="binance_usdm",
        account_scope=ACCOUNT_SCOPE,
        symbol="BTCUSDT",
        income_type="FUNDING_FEE",
        amount=Decimal(amount),
        asset="USDT",
        occurred_at_utc=occurred,
        source_ref="fixture:income",
    )


def test_missing_adapter_is_unknown_and_not_none_observed() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=None,
    )
    assert outcome.status == FUNDING_STATUS_UNKNOWN
    assert outcome.authoritative is False
    assert outcome.provenance is not None
    assert outcome.provenance.status == "UNKNOWN"


def test_covered_window_without_events_is_none_observed() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=_funding_adapter(),
    )
    assert outcome.status == FUNDING_STATUS_NONE_OBSERVED
    assert outcome.provenance is not None
    assert outcome.provenance.status == "NONE_OBSERVED"
    assert outcome.provenance.amount_usdt == Decimal("0")


def test_realized_funding_is_attributed_as_cost() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=_funding_adapter(records=[_income_record("-0.0123")]),
    )
    assert outcome.status == FUNDING_STATUS_REALIZED
    assert outcome.provenance is not None
    assert outcome.provenance.amount_usdt == Decimal("0.0123")
    assert outcome.provenance.event_ids == ("income-1",)


def test_funding_rate_can_never_become_realized_funding() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=_funding_adapter(),
        funding_rate=Decimal("0.00003621"),
    )
    assert outcome.status == FUNDING_STATUS_UNKNOWN
    assert REASON_FUNDING_RATE_IS_NOT_REALIZED in outcome.reasons


def test_non_account_statement_source_can_never_back_realized_funding() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=_funding_adapter(
            records=[_income_record("-0.0123")], evidence_class=EVIDENCE_CLASS_FIXTURE
        ),
    )
    assert outcome.status == FUNDING_STATUS_UNKNOWN
    assert "FUNDING_EVIDENCE_NOT_ACCOUNT_STATEMENT" in outcome.reasons


def test_funding_account_scope_must_match_the_measurement_scope() -> None:
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope="other-account",
        adapter=_funding_adapter(),
    )
    assert outcome.status == FUNDING_STATUS_UNKNOWN
    assert "FUNDING_ACCOUNT_SCOPE_MISMATCH" in outcome.reasons


def test_uncovered_window_is_unknown_not_none_observed() -> None:
    page = IncomePage(
        records=(),
        coverage_start_utc=ENTRY_TS,
        coverage_end_utc="2026-09-23T00:01:00Z",
        has_more=False,
        source_ref="fixture:partial",
    )
    adapter = FixtureIncomeAdapter(
        pages=(page,),
        source_ref=page.source_ref,
        account_scope=ACCOUNT_SCOPE,
        evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    )
    outcome = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        account_scope=ACCOUNT_SCOPE,
        adapter=adapter,
    )
    assert outcome.status == FUNDING_STATUS_UNKNOWN
    assert "FUNDING_COVERAGE_INCOMPLETE" in outcome.reasons


# ---------------------------------------------------------------------------
# HEDGE flat verification
# ---------------------------------------------------------------------------


class _Reader:
    def __init__(self, row) -> None:
        self._row = row

    def fetch_position(self, symbol: str, position_side: str):  # noqa: ANN001
        if isinstance(self._row, Exception):
            raise self._row
        return self._row


def test_flat_verification_is_unknown_without_a_reader() -> None:
    outcome = futures_hedge_flat_verification(
        None, symbol="BTCUSDT", position_side="LONG", observed_at_utc=EXIT_TS
    )
    assert outcome.status == FLAT_STATUS_UNKNOWN
    assert outcome.verification is None
    assert outcome.flat is False


def test_unreadable_position_is_unknown_never_flat() -> None:
    outcome = futures_hedge_flat_verification(
        _Reader(RuntimeError("network")),
        symbol="BTCUSDT",
        position_side="LONG",
        observed_at_utc=EXIT_TS,
    )
    assert outcome.status == FLAT_STATUS_UNKNOWN
    assert outcome.verification is None


def test_missing_position_amount_is_unknown() -> None:
    outcome = futures_hedge_flat_verification(
        _Reader({"symbol": "BTCUSDT"}),
        symbol="BTCUSDT",
        position_side="LONG",
        observed_at_utc=EXIT_TS,
    )
    assert outcome.status == FLAT_STATUS_UNKNOWN
    assert "POSITION_QUANTITY_UNKNOWN" in outcome.reasons


def test_explicit_zero_position_is_flat() -> None:
    outcome = futures_hedge_flat_verification(
        _Reader({"symbol": "BTCUSDT", "positionSide": "LONG", "positionAmt": "0"}),
        symbol="BTCUSDT",
        position_side="LONG",
        observed_at_utc=EXIT_TS,
    )
    assert outcome.status == FLAT_STATUS_FLAT
    assert outcome.verification is not None
    assert outcome.verification.is_flat is True
    assert outcome.verification.quantity == Decimal("0")


def test_open_position_is_not_flat_and_has_no_verification() -> None:
    outcome = futures_hedge_flat_verification(
        _Reader({"positionAmt": "-0.001"}),
        symbol="BTCUSDT",
        position_side="SHORT",
        observed_at_utc=EXIT_TS,
    )
    assert outcome.status == FLAT_STATUS_NOT_FLAT
    assert outcome.verification is None
    assert outcome.quantity == Decimal("-0.001")


# ---------------------------------------------------------------------------
# persisted fill projection + arrival-BBO binding
# ---------------------------------------------------------------------------


def _execution_row(**overrides) -> dict:
    row = {
        "fill_id": "order-1:0",
        "symbol": "BTCUSDT",
        "side": "buy",
        "amount": "0.001",
        "price": "50000",
        "fee_usdt": "0.025",
        "fee_source": "EXECUTION_TRUTH",
        "filled_at": "2026-09-23T00:00:01.100Z",
        "venue_trade_id": "trade-1",
        "venue_filled_at": "2026-09-23T00:00:01Z",
        "arrival_bbo_observation_id": None,
    }
    row.update(overrides)
    return row


def test_execution_row_projects_to_a_measurement_fill() -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(), order_id="order-1", position_side="LONG", commission_asset="USDT"
    )
    assert fill.fill_id == "trade-1"
    assert fill.venue_timestamp == "2026-09-23T00:00:01Z"
    assert fill.commission_amount == Decimal("0.025")
    assert fill.commission_asset == "USDT"


def test_fee_value_without_venue_provenance_stays_unknown() -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(fee_source=None),
        order_id="order-1",
        position_side="LONG",
        commission_asset="USDT",
    )
    assert fill.commission_amount is None
    assert fill.commission_asset == ""
    assert futures_fee_provenance(fill).status == FEE_STATUS_UNKNOWN


def test_fill_without_venue_timestamp_is_rejected() -> None:
    with pytest.raises(Exception, match=REASON_FILL_VENUE_TIMESTAMP_MISSING):
        trade_fill_from_execution_row(
            _execution_row(venue_filled_at=None),
            order_id="order-1",
            position_side="LONG",
            commission_asset="USDT",
        )


def _store_with_observation(
    tmp_path: Path, *, received_at: str, bid: str = "49999", ask: str = "50001"
) -> ArrivalBboStore:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(
        ArrivalBboObservation(
            observation_id="obs-1",
            venue="binance_usdm",
            symbol="BTCUSDT",
            observed_at_utc="2026-09-23T00:00:00.900Z",
            received_at_utc=received_at,
            bid=Decimal(bid),
            ask=Decimal(ask),
            source=f"{SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM}@binance_usdm:bookTicker",
            capture_id="capture-1",
        )
    )
    return store


def test_missing_observation_leaves_the_fill_unbound(tmp_path: Path) -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(), order_id="order-1", position_side="LONG", commission_asset="USDT"
    )
    bound = bind_trade_fill_arrival(
        fill,
        store=ArrivalBboStore(tmp_path / "empty.db"),
        leg_role="ENTRY",
        arrival_ts_utc=fill.local_timestamp,
        entry_notional=Decimal("50"),
    )
    assert bound.arrival_bbo_observation_id == ""
    assert bound.arrival_slippage_usdt is None


def test_fresh_observation_binds_with_local_receive_clock(tmp_path: Path) -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(), order_id="order-1", position_side="LONG", commission_asset="USDT"
    )
    store = _store_with_observation(tmp_path, received_at="2026-09-23T00:00:01.000Z")
    bound = bind_trade_fill_arrival(
        fill,
        store=store,
        leg_role="ENTRY",
        arrival_ts_utc=fill.local_timestamp,
        entry_notional=Decimal("50"),
    )
    assert bound.arrival_bbo_observation_id == "obs-1"
    assert bound.arrival_slippage_usdt is not None


def test_stale_observation_is_not_bound(tmp_path: Path) -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(), order_id="order-1", position_side="LONG", commission_asset="USDT"
    )
    store = _store_with_observation(tmp_path, received_at="2026-09-23T00:00:00.000Z")
    bound = bind_trade_fill_arrival(
        fill,
        store=store,
        leg_role="ENTRY",
        arrival_ts_utc=fill.local_timestamp,
        entry_notional=Decimal("50"),
    )
    assert bound.arrival_bbo_observation_id == ""


def test_future_observation_is_never_bound(tmp_path: Path) -> None:
    fill = trade_fill_from_execution_row(
        _execution_row(), order_id="order-1", position_side="LONG", commission_asset="USDT"
    )
    store = _store_with_observation(tmp_path, received_at="2026-09-23T00:00:02.000Z")
    bound = bind_trade_fill_arrival(
        fill,
        store=store,
        leg_role="ENTRY",
        arrival_ts_utc=fill.local_timestamp,
        entry_notional=Decimal("50"),
    )
    assert bound.arrival_bbo_observation_id == ""


# ---------------------------------------------------------------------------
# bundle
# ---------------------------------------------------------------------------


def test_bundle_is_incomplete_while_any_leg_is_unknown() -> None:
    bundle = provenance_bundle(
        entry=_trade_fill(),
        exit=_trade_fill(fill_id="trade-2", side="SELL"),
        funding=futures_funding_provenance(
            symbol="BTCUSDT",
            entry_ts_utc=ENTRY_TS,
            exit_ts_utc=EXIT_TS,
            account_scope=ACCOUNT_SCOPE,
            adapter=None,
        ),
        flat=futures_hedge_flat_verification(
            None, symbol="BTCUSDT", position_side="LONG", observed_at_utc=EXIT_TS
        ),
    )
    assert bundle.complete is False
    assert any(item.startswith("FUNDING:") for item in bundle.reasons)
    assert any(item.startswith("FLAT:") for item in bundle.reasons)


def test_bundle_completes_with_fee_funding_and_flat_evidence() -> None:
    bundle = provenance_bundle(
        entry=_trade_fill(),
        exit=_trade_fill(fill_id="trade-2", side="SELL"),
        funding=futures_funding_provenance(
            symbol="BTCUSDT",
            entry_ts_utc=ENTRY_TS,
            exit_ts_utc=EXIT_TS,
            account_scope=ACCOUNT_SCOPE,
            adapter=_funding_adapter(),
        ),
        flat=futures_hedge_flat_verification(
            _Reader({"positionAmt": "0"}),
            symbol="BTCUSDT",
            position_side="LONG",
            observed_at_utc=EXIT_TS,
        ),
    )
    assert bundle.complete is True
    assert bundle.reasons == ()
    assert bundle.to_payload()["complete"] is True


def test_canonical_slippage_quantizes_bps_at_one_micro_bps():
    """Human Decision 2026-09-26: bm-economic-edge-roundtrip-v1 canonical slippage."""
    assert SLIPPAGE_BPS_QUANTUM == Decimal("0.000001")
    assert canonical_slippage_bps(Decimal("-0.829737802854298041818785263848157")) == Decimal(
        "-0.829738"
    )
    # ROUND_HALF_EVEN: exact .5 goes to the even neighbour, and the raw value is untouched
    raw = Decimal("0.0000015")
    assert canonical_slippage_bps(raw) == Decimal("0.000002")
    assert raw == Decimal("0.0000015")
    assert canonical_slippage_bps(Decimal("0.0000025")) == Decimal("0.000002")


def test_canonical_slippage_usdt_is_terminating_and_preserves_net_bps():
    """The real R8#3 raw value canonicalizes, and net_bps is unchanged by the rule."""
    entry_notional = Decimal("49.409100")
    raw_usdt = Decimal("-0.004099659807500829737802854298")
    bps_raw = raw_usdt / entry_notional * Decimal("10000")
    canonical_usdt = canonical_slippage_usdt(
        slippage_bps=bps_raw, entry_notional=entry_notional
    )
    assert canonical_usdt == Decimal("-0.0040996607815800")
    significant = len(
        format(canonical_usdt.normalize(), "f").lstrip("-").replace(".", "").lstrip("0")
    )
    assert significant <= 18  # canonical_decimal's bound

    gross_pnl = Decimal("-0.004100")
    fee = Decimal("0.04940705")
    for slippage in (raw_usdt, canonical_usdt):
        net_pnl = gross_pnl - fee - slippage
        net_bps = (net_pnl / entry_notional * Decimal("10000")).quantize(
            Decimal("0.000001")
        )
        assert net_bps == Decimal("-9.999654")
