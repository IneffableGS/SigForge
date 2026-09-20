"""HG12-D FINAL CLOSE - adversarial tests for the lifecycle consumption bridge.

Offline only: in-memory fixtures, tmp_path databases, no network, no order, no
position change, no production artifact. The real ``data/sigforge.db`` is only
ever READ, and the test proves that reading it changes nothing.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.bbo_truth import ArrivalBboObservation, ArrivalBboStore
from sigforge.application.economic_lifecycle import SampleBinding, parse_execution_fill
from sigforge.application.funding_truth import (
    RealizedFundingEvent,
    RealizedFundingSource,
)
from sigforge.application.lifecycle_consumption import (
    ACCOUNT_SCOPE_UNPROVEN,
    CERTIFICATION_TRACK_BLOCKED,
    FEE_STATE_EXPLICIT_ZERO,
    FEE_STATE_INCOHERENT,
    FEE_STATE_MEASURED,
    FEE_STATE_UNKNOWN,
    FEE_UNIT_DECLARED,
    FEE_UNIT_VENUE_VERIFIED,
    STATUS_NOT_ELIGIBLE,
    AccountScope,
    LifecycleDeclarationError,
    account_scope_declaration,
    classify_fee,
    consume_funding,
    consume_leg_slippage,
    consume_lifecycle,
    declare_lifecycle,
    fee_unit_provenance,
    funding_unknown,
    leg_fee_cost,
    read_fill_truths,
    runtime_capability_matrix,
)
from sigforge.application.sample_cost_eligibility import STATUS_ELIGIBLE
from sigforge.persistence.repository import Repository

SYMBOL = "BTC/USDT"
VENUE = "binance_usdm"
REAL_VENUE_SOURCE = "REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker"
ENTRY_TS = "2026-09-20T00:00:00Z"
EXIT_TS = "2026-09-20T04:00:00Z"


def _binding() -> SampleBinding:
    return SampleBinding(
        research_unit_ref="ru-hg12d-test",
        lock_sha256="a" * 64,
        dataset_identity_fingerprint="b" * 64,
        hypothesis_identity_fingerprint="c" * 64,
    )


def _row(
    fill_id: str,
    *,
    side: str = "buy",
    ts: str = ENTRY_TS,
    price: str = "100",
    amount: str = "1",
    fee: str | None = None,
    fee_source: str = "",
    obs: str = "",
    recv: str = "",
    bps: str | None = None,
    symbol: str = SYMBOL,
) -> dict:
    return {
        "fill_id": fill_id,
        "symbol": symbol,
        "side": side,
        "amount": amount,
        "price": price,
        "filled_at": ts,
        "fee_usdt": fee,
        "venue_trade_id": None,
        "venue_filled_at": None,
        "fee_source": fee_source,
        "arrival_bbo_observation_id": obs,
        "arrival_bbo_received_at": recv,
        "arrival_slippage_bps": bps,
    }


def _fill(fill_id: str, **kw):
    return parse_execution_fill(_row(fill_id, **kw))


def _measured(fill_id: str, *, side: str = "buy", ts: str = ENTRY_TS, price: str = "100",
              amount: str = "1", bps: str = "0", suffix: str = "",
              symbol: str = SYMBOL) -> object:
    """One fill with coherent execution truth and a stored arrival-BBO triple."""
    return _fill(
        fill_id,
        side=side,
        ts=ts,
        price=price,
        amount=amount,
        fee="0.05",
        fee_source="EXECUTION_TRUTH",
        obs=f"obs-{fill_id}{suffix}",
        recv=ts,
        bps=bps,
        symbol=symbol,
    )


def _funding_source(*, start: str = "2026-09-19T23:00:00Z", end: str = "2026-09-20T05:00:00Z"):
    return RealizedFundingSource(
        source_ref="stmt-1", venue=VENUE, coverage_start_utc=start, coverage_end_utc=end
    )


def _funding_event(amount: str = "-0.01", occurred: str = "2026-09-20T02:00:00Z"):
    return RealizedFundingEvent(
        event_id="funding-1",
        symbol=SYMBOL,
        venue=VENUE,
        amount_usdt=Decimal(amount),
        occurred_at_utc=occurred,
    )


def _authoritative_funding(symbol: str = SYMBOL, entry: str = ENTRY_TS, exit_: str = EXIT_TS):
    return consume_funding(
        symbol=symbol,
        entry_ts_utc=entry,
        exit_ts_utc=exit_,
        source=_funding_source(),
        events=[_funding_event()],
    )


def _observe(store: ArrivalBboStore, *, observation_id: str, received_at: str,
             bid: str = "100", ask: str = "100"):
    from sigforge.contracts.canonical_serialization import canonical_timestamp

    return store.append(
        ArrivalBboObservation(
            observation_id=observation_id,
            venue=VENUE,
            symbol=SYMBOL,
            observed_at_utc=canonical_timestamp(received_at),
            received_at_utc=canonical_timestamp(received_at),
            bid=Decimal(bid),
            ask=Decimal(ask),
            source=REAL_VENUE_SOURCE,
            capture_id="cap-hg12d",
        )
    )


# ---------------------------------------------------------------------------
# 1. Execution truth -> RealFill consumer
# ---------------------------------------------------------------------------


def test_real_fill_projects_every_execution_provenance_column() -> None:
    row = _row(
        "f1",
        fee="0.05",
        fee_source="EXECUTION_TRUTH",
        obs="obs-1",
        recv="2026-09-20T00:00:00.000000Z",
        bps="1.25",
    )
    row["venue_trade_id"] = "trade-1"
    row["venue_filled_at"] = "2026-09-20T00:00:01Z"
    fill = parse_execution_fill(row)
    assert fill.venue_trade_id == "trade-1"
    assert fill.venue_filled_at == "2026-09-20T00:00:01.000000Z"
    assert fill.fee_source == "EXECUTION_TRUTH"
    assert fill.arrival_bbo_observation_id == "obs-1"
    assert fill.arrival_bbo_received_at == "2026-09-20T00:00:00.000000Z"
    assert fill.arrival_slippage_bps == Decimal("1.25")


def test_real_fill_keeps_null_provenance_null() -> None:
    """The two real BTC fills: NULL provenance is never turned into a value."""
    fills = tuple(
        parse_execution_fill(
            {
                "fill_id": fill_id,
                "symbol": SYMBOL,
                "side": "buy",
                "amount": "0.0011",
                "price": price,
                "filled_at": ts,
                "fee_usdt": None,
                "venue_trade_id": None,
                "venue_filled_at": None,
                "fee_source": None,
                "arrival_bbo_observation_id": None,
                "arrival_bbo_received_at": None,
                "arrival_slippage_bps": None,
            }
        )
        for fill_id, price, ts in (
            ("23271204159:1", "66183.1", "2026-07-22T03:14:20.000429+00:00"),
            ("23291391107:1", "65929.4", "2026-07-22T05:48:00.136565+00:00"),
        )
    )
    for fill in fills:
        assert fill.fee_usdt is None
        assert fill.venue_trade_id is None
        assert fill.venue_filled_at is None
        assert fill.fee_source == ""
        assert fill.arrival_bbo_observation_id == ""
        assert fill.arrival_bbo_received_at == ""
        assert fill.arrival_slippage_bps is None


def test_read_fill_truths_round_trips_a_written_row(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert repo.record_fill(
        fill_id="f1",
        symbol=SYMBOL,
        side="buy",
        amount=Decimal("1"),
        price=Decimal("100"),
        fee_usdt=Decimal("0.05"),
        intent_type="open_long",
        immutable=True,
        venue_trade_id="trade-1",
        venue_filled_at="2026-09-20T00:00:01.000000Z",
        fee_source="EXECUTION_TRUTH",
        arrival_bbo_observation_id="obs-1",
        arrival_bbo_received_at="2026-09-20T00:00:00.000000Z",
        arrival_slippage_bps=Decimal("1.25"),
    )
    fills = read_fill_truths(repo, SYMBOL)
    assert len(fills) == 1
    fill = fills[0]
    assert fill.venue_trade_id == "trade-1"
    assert fill.fee_source == "EXECUTION_TRUTH"
    assert fill.arrival_slippage_bps == Decimal("1.25")
    # reading never adds a row
    assert repo.get_fill("f1") is not None
    assert len(read_fill_truths(repo)) == 1


# ---------------------------------------------------------------------------
# 2. lifecycle shapes
# ---------------------------------------------------------------------------


def test_single_entry_single_exit_declares_a_complete_lifecycle() -> None:
    fills = [_measured("e1"), _measured("x1", side="sell", ts=EXIT_TS, price="101")]
    declared = declare_lifecycle(fills=fills, entry_fill_ids=["e1"], exit_fill_ids=["x1"])
    assert declared.complete and not declared.unclosed
    assert declared.position_side == "long"
    assert declared.entry_qty == declared.exit_qty == Decimal("1")


def test_multi_fill_entry_and_multi_fill_exit_are_representable() -> None:
    fills = [
        _measured("e1", ts="2026-09-20T00:00:00Z", price="100", amount="1"),
        _measured("e2", ts="2026-09-20T01:00:00Z", price="102", amount="1"),
        _measured("x1", side="sell", ts=EXIT_TS, price="105", amount="1"),
        _measured("x2", side="sell", ts="2026-09-20T05:00:00Z", price="106", amount="1"),
    ]
    declared = declare_lifecycle(
        fills=fills, entry_fill_ids=["e1", "e2"], exit_fill_ids=["x1", "x2"]
    )
    assert declared.complete
    assert declared.entry_qty == declared.exit_qty == Decimal("2")


def test_add_position_lifecycle_is_explicitly_declarable() -> None:
    """A BUY 0.001 + B BUY 0.001 -> C SELL 0.002 lifecycle (the real shape)."""
    fills = [
        _fill("A", amount="0.001", ts="2026-07-22T03:14:20Z", fee="0.01",
              fee_source="EXECUTION_TRUTH", obs="oA", recv="2026-07-22T03:14:20Z", bps="0"),
        _fill("B", amount="0.001", ts="2026-07-22T05:48:00Z", fee="0.01",
              fee_source="EXECUTION_TRUTH", obs="oB", recv="2026-07-22T05:48:00Z", bps="0"),
        _fill("C", side="sell", amount="0.002", ts="2026-07-23T00:00:00Z", price="70000",
              fee="0.02", fee_source="EXECUTION_TRUTH", obs="oC",
              recv="2026-07-23T00:00:00Z", bps="0"),
    ]
    declared = declare_lifecycle(fills=fills, entry_fill_ids=["A", "B"], exit_fill_ids=["C"])
    assert declared.complete
    assert declared.entry_fill_ids == ("A", "B")
    assert declared.entry_qty == Decimal("0.002")
    result = consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["A", "B"],
        exit_fill_ids=["C"],
        funding=_authoritative_funding(),
    )
    assert result.sample is not None and result.sample.state == "COMPLETE"
    assert result.sample.entry_event.components == ("A", "B")


def test_partial_close_is_not_a_complete_lifecycle() -> None:
    fills = [
        _measured("e1", amount="2"),
        _measured("x1", side="sell", ts=EXIT_TS, amount="1", price="101"),
    ]
    declared = declare_lifecycle(fills=fills, entry_fill_ids=["e1"], exit_fill_ids=["x1"])
    assert not declared.complete
    assert "LIFECYCLE_QTY_MISMATCH" in declared.reasons
    result = consume_lifecycle(
        fills=fills, binding=_binding(), entry_fill_ids=["e1"], exit_fill_ids=["x1"]
    )
    assert result.sample is None
    assert result.status == STATUS_NOT_ELIGIBLE


def test_unclosed_lifecycle_never_gets_a_synthetic_exit() -> None:
    """The real OPEN position: two entries, no exit -> no sample, no invention."""
    fills = [
        _fill("23271204159:1", amount="0.0011", price="66183.1",
              ts="2026-07-22T03:14:20.000429+00:00"),
        _fill("23291391107:1", amount="0.0011", price="65929.4",
              ts="2026-07-22T05:48:00.136565+00:00"),
    ]
    result = consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["23271204159:1", "23291391107:1"],
    )
    assert result.status == STATUS_NOT_ELIGIBLE
    assert result.sample is None
    assert result.sample_state == "EXCLUDE"
    assert "UNCLOSED_LIFECYCLE" in result.blockers


def test_structurally_impossible_declarations_are_rejected() -> None:
    fills = [_measured("e1"), _measured("x1", side="sell", ts=EXIT_TS, price="101")]
    with pytest.raises(LifecycleDeclarationError):
        declare_lifecycle(fills=fills, entry_fill_ids=[])
    with pytest.raises(LifecycleDeclarationError):
        declare_lifecycle(fills=fills, entry_fill_ids=["missing"])
    with pytest.raises(LifecycleDeclarationError):
        declare_lifecycle(fills=fills, entry_fill_ids=["e1", "e1"])
    with pytest.raises(LifecycleDeclarationError):
        declare_lifecycle(fills=fills, entry_fill_ids=["e1"], exit_fill_ids=["e1"])


def test_mixed_symbol_lifecycle_is_not_a_lifecycle() -> None:
    fills = [
        _measured("e1"),
        _measured("x1", side="sell", ts=EXIT_TS, price="101", symbol="ETH/USDT"),
    ]
    declared = declare_lifecycle(fills=fills, entry_fill_ids=["e1"], exit_fill_ids=["x1"])
    assert "LIFECYCLE_MIXED_SYMBOL" in declared.reasons
    assert not declared.complete


# ---------------------------------------------------------------------------
# 3. fee provenance
# ---------------------------------------------------------------------------


def test_measured_fee_requires_a_corroborating_source() -> None:
    assert classify_fee(_fill("a", fee="0.05", fee_source="EXECUTION_TRUTH")).state == (
        FEE_STATE_MEASURED
    )
    value_without_source = classify_fee(_fill("b", fee="0.05"))
    assert value_without_source.state == FEE_STATE_INCOHERENT
    assert not value_without_source.usable
    source_without_value = classify_fee(_fill("c", fee=None, fee_source="EXECUTION_TRUTH"))
    assert source_without_value.state == FEE_STATE_INCOHERENT
    assert not source_without_value.usable


def test_explicit_zero_fee_is_valid_while_missing_fee_is_unknown() -> None:
    explicit_zero = classify_fee(_fill("a", fee="0", fee_source="EXECUTION_TRUTH"))
    assert explicit_zero.state == FEE_STATE_EXPLICIT_ZERO
    assert explicit_zero.usable and explicit_zero.fee_usdt == Decimal("0")
    missing = classify_fee(_fill("b", fee=None))
    assert missing.state == FEE_STATE_UNKNOWN
    assert missing.fee_usdt is None and not missing.usable
    # a whole leg with a missing member can never be summed into a zero
    leg = leg_fee_cost([_fill("a", fee="0", fee_source="EXECUTION_TRUTH"), _fill("b")],
                       leg_role="ENTRY")
    assert not leg.usable
    assert leg.fee_usdt is None


def test_explicit_zero_survives_into_the_sample_as_zero() -> None:
    fills = [
        _fill("e1", fee="0", fee_source="EXECUTION_TRUTH", obs="oe", recv=ENTRY_TS, bps="0"),
        _fill("x1", side="sell", ts=EXIT_TS, price="101", fee="0",
              fee_source="EXECUTION_TRUTH", obs="ox", recv=EXIT_TS, bps="0"),
    ]
    result = consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["e1"],
        exit_fill_ids=["x1"],
        funding=_authoritative_funding(),
    )
    assert result.sample is not None
    assert result.sample.fee == Decimal("0")


def test_missing_fee_never_produces_a_sample() -> None:
    fills = [
        _fill("e1", obs="oe", recv=ENTRY_TS, bps="0"),
        _fill("x1", side="sell", ts=EXIT_TS, price="101", obs="ox", recv=EXIT_TS, bps="0"),
    ]
    result = consume_lifecycle(
        fills=fills, binding=_binding(), entry_fill_ids=["e1"], exit_fill_ids=["x1"]
    )
    assert result.sample is None
    assert "FEE_LEG_UNKNOWN" in result.blockers
    assert result.sample_state == "FAIL"


# ---------------------------------------------------------------------------
# 4. arrival-BBO slippage consumption
# ---------------------------------------------------------------------------


def test_stored_arrival_triple_is_consumed_with_the_directional_side() -> None:
    entry = _measured("e1", bps="1.5")
    leg = consume_leg_slippage([entry], leg_role="ENTRY", position_side="long")
    assert leg.attributed
    assert leg.slippage_bps == Decimal("1.5")
    assert leg.result.benchmark_side == "ask"  # LONG entry -> ask
    exit_leg = consume_leg_slippage(
        [_measured("x1", side="sell", ts=EXIT_TS, price="101", bps="2.5")],
        leg_role="EXIT",
        position_side="long",
    )
    assert exit_leg.attributed
    assert exit_leg.result.benchmark_side == "bid"  # LONG exit -> bid


@pytest.mark.parametrize(
    "kwargs",
    [
        {"obs": "", "recv": ENTRY_TS, "bps": "1.25"},
        {"obs": "obs-1", "recv": "", "bps": "1.25"},
        {"obs": "obs-1", "recv": ENTRY_TS, "bps": None},
    ],
)
def test_incomplete_arrival_triple_is_unknown(kwargs) -> None:
    fill = _fill("e1", fee="0.05", fee_source="EXECUTION_TRUTH", **kwargs)
    leg = consume_leg_slippage([fill], leg_role="ENTRY", position_side="long")
    assert not leg.attributed
    assert leg.slippage_bps is None


def test_store_reverification_confirms_or_rejects_the_stored_value(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    _observe(store, observation_id="obs-e1", received_at=ENTRY_TS, bid="99", ask="100")

    confirmed = consume_leg_slippage(
        [_measured("e1", bps="0")], leg_role="ENTRY", position_side="long", store=store
    )
    assert confirmed.attributed and confirmed.slippage_bps == Decimal("0")

    mismatched = consume_leg_slippage(
        [_measured("e1", bps="5")], leg_role="ENTRY", position_side="long", store=store
    )
    assert not mismatched.attributed
    assert "SLIPPAGE_STORED_VALUE_MISMATCH" in mismatched.result.reasons

    empty_store = ArrivalBboStore(tmp_path / "empty.db")
    unreadable = consume_leg_slippage(
        [_measured("e1", bps="0")],
        leg_role="ENTRY",
        position_side="long",
        store=empty_store,
    )
    assert not unreadable.attributed
    assert "SLIPPAGE_OBSERVATION_UNREADABLE" in unreadable.result.reasons


def test_missing_slippage_never_produces_a_sample() -> None:
    fills = [
        _fill("e1", fee="0.05", fee_source="EXECUTION_TRUTH"),
        _fill("x1", side="sell", ts=EXIT_TS, price="101", fee="0.05",
              fee_source="EXECUTION_TRUTH"),
    ]
    result = consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["e1"],
        exit_fill_ids=["x1"],
        funding=_authoritative_funding(),
    )
    assert result.sample is None
    assert result.sample_state == "FAIL"
    assert "MISSING_SLIPPAGE" in result.sample_reason_code


# ---------------------------------------------------------------------------
# 5. funding attribution
# ---------------------------------------------------------------------------


def test_realized_funding_flips_the_venue_sign_into_a_cost() -> None:
    truth = _authoritative_funding()
    assert truth.authoritative
    assert truth.amount_usdt == Decimal("0.01")  # venue -0.01 -> strategy paid 0.01


def test_full_coverage_without_events_is_a_valid_zero() -> None:
    truth = consume_funding(
        symbol=SYMBOL, entry_ts_utc=ENTRY_TS, exit_ts_utc=EXIT_TS,
        source=_funding_source(), events=[],
    )
    assert truth.authoritative and truth.explicit_zero
    assert truth.amount_usdt == Decimal("0")


def test_missing_or_incomplete_authority_is_unknown_never_zero() -> None:
    assert funding_unknown().amount_usdt is None
    no_source = consume_funding(
        symbol=SYMBOL, entry_ts_utc=ENTRY_TS, exit_ts_utc=EXIT_TS, events=[_funding_event()]
    )
    assert no_source.amount_usdt is None
    uncovered = consume_funding(
        symbol=SYMBOL, entry_ts_utc="2026-09-18T00:00:00Z", exit_ts_utc=EXIT_TS,
        source=_funding_source(), events=[_funding_event()],
    )
    assert uncovered.amount_usdt is None
    assert not uncovered.authoritative


def test_market_data_rate_can_never_stand_in_for_realized_funding() -> None:
    rate_source = RealizedFundingSource(
        source_ref="funding-rate-feed",
        venue=VENUE,
        coverage_start_utc="2026-09-19T23:00:00Z",
        coverage_end_utc="2026-09-20T05:00:00Z",
        source_class="MARKET_DATA",
    )
    truth = consume_funding(
        symbol=SYMBOL, entry_ts_utc=ENTRY_TS, exit_ts_utc=EXIT_TS,
        source=rate_source, events=[_funding_event()],
    )
    assert not truth.authoritative
    assert truth.amount_usdt is None
    assert "FUNDING_RATE_IS_NOT_REALIZED" in truth.attribution.reasons


def test_missing_funding_authority_never_produces_a_sample() -> None:
    fills = [
        _measured("e1", bps="0"),
        _measured("x1", side="sell", ts=EXIT_TS, price="101", bps="0"),
    ]
    result = consume_lifecycle(
        fills=fills, binding=_binding(), entry_fill_ids=["e1"], exit_fill_ids=["x1"]
    )
    assert result.sample is None
    assert "MISSING_FUNDING" in result.sample_reason_code
    assert "FUNDING_NOT_AUTHORITATIVE" in result.blockers


# ---------------------------------------------------------------------------
# 6. the producer boundary
# ---------------------------------------------------------------------------


def _complete_lifecycle(**kw):
    fills = [
        _measured("e1", bps="1.5"),
        _measured("x1", side="sell", ts=EXIT_TS, price="101", bps="2.5"),
    ]
    return consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["e1"],
        exit_fill_ids=["x1"],
        funding=_authoritative_funding(),
        **kw,
    )


def test_complete_lifecycle_produces_a_measurement_sample_but_no_certification() -> None:
    result = _complete_lifecycle()
    assert result.status == STATUS_ELIGIBLE
    assert result.eligibility is not None
    assert result.eligibility.status == STATUS_ELIGIBLE
    assert result.sample is not None and result.sample.state == "COMPLETE"
    # lifecycle slippage = entry + exit (HG-11, 1.5 + 2.5 bps) converted to the
    # HG-13 USDT settlement unit at the entry notional (100 USDT -> 0.04 USDT)
    assert result.slippage is not None and result.slippage.total_bps == Decimal("4.0")
    assert result.sample.slippage == Decimal("0.0400")
    assert result.sample.fee == Decimal("0.10")
    assert result.sample.funding == Decimal("0.01")
    # the frozen HG-13 arithmetic still reproduces net_bps exactly
    assert result.sample.net_bps == Decimal("85.000000")
    assert result.eligibility.net_bps_sample == result.eligibility.net_bps_from_costs
    # account scope has no venue-authoritative binding: the certification track
    # is blocked, and the certification sample is therefore never exposed
    assert result.account_scope.status == ACCOUNT_SCOPE_UNPROVEN
    assert result.certification_track == CERTIFICATION_TRACK_BLOCKED
    assert result.certification_sample is None


def test_account_scope_declaration_cannot_be_made_proven_locally() -> None:
    declaration = account_scope_declaration()
    assert declaration.status == ACCOUNT_SCOPE_UNPROVEN
    assert not declaration.proven
    assert AccountScope().status == ACCOUNT_SCOPE_UNPROVEN
    # both certification-track gates are independent and fail closed
    result = _complete_lifecycle()
    assert result.certification_track == CERTIFICATION_TRACK_BLOCKED
    assert "ACCOUNT_SCOPE_UNPROVEN" in result.certification_blockers
    assert "FEE_UNIT_NOT_VENUE_VERIFIED" in result.certification_blockers


def test_fee_unit_is_never_silently_treated_as_venue_verified() -> None:
    """A base-asset fee cannot silently pass as USDT at the consumption boundary."""
    assert fee_unit_provenance() == FEE_UNIT_DECLARED
    assert fee_unit_provenance() != FEE_UNIT_VENUE_VERIFIED
    result = _complete_lifecycle()
    assert result.fee_unit == FEE_UNIT_DECLARED
    # the measurement sample exists, but it can never reach the certification
    # track while the fee's unit is only declared by the store contract
    assert result.sample is not None
    assert result.certification_sample is None
    assert (
        runtime_capability_matrix()["runtime_data"]["fee_unit_provenance"]
        == FEE_UNIT_DECLARED
    )
    assert (
        "base_asset_fee_as_usdt_without_a_declared_conversion"
        in runtime_capability_matrix()["never_inferred"]
    )


def test_double_counted_spread_or_impact_is_rejected() -> None:
    result = _complete_lifecycle(feedback_components=("spread_assumption",))
    assert result.sample is not None  # the measurement still exists ...
    assert result.status == STATUS_NOT_ELIGIBLE  # ... but it is not eligible
    assert any("DOUBLE_COUNTED" in blocker for blocker in result.blockers)


def test_consume_lifecycle_json_payload_is_serialisable() -> None:
    payload = _complete_lifecycle().to_payload()
    assert payload["sample_state"] == "COMPLETE"
    assert payload["certification_track"] == CERTIFICATION_TRACK_BLOCKED
    assert payload["account_scope"]["status"] == ACCOUNT_SCOPE_UNPROVEN


def test_capability_matrix_never_claims_runtime_data() -> None:
    matrix = runtime_capability_matrix()
    assert all(matrix["code_ready"].values())
    runtime = matrix["runtime_data"]
    assert runtime["realized_funding_income_rows"] == "NOT_AVAILABLE"
    assert runtime["continuous_arrival_bbo"] == "NOT_AVAILABLE"
    assert runtime["account_scope"] == ACCOUNT_SCOPE_UNPROVEN
    assert runtime["sign_convention_verified"] is False
    assert "market_data_funding_rate" in matrix["never_inferred"]
    assert "api_key_fingerprint_as_account_identity" in matrix["never_inferred"]


# ---------------------------------------------------------------------------
# 7. boundaries: no authority, no artifact, no real data mutation
# ---------------------------------------------------------------------------


def test_bridge_imports_no_authority_or_frozen_zone_module() -> None:
    module = importlib.import_module("sigforge.application.lifecycle_consumption")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    forbidden = {
        "sigforge.layer5_execution",
        "sigforge.layer7_evolution.ledger",
        "sigforge.application.research_certification",
        "sigforge.application.certified_candidate",
        "sigforge.application.qualification_result_producer",
        "sigforge.application.qualification_result_store",
        "sigforge.application.evidence_package_producer",
        "sigforge.application.production_strategy_registry",
        "sigforge.core.secrets",
    }
    assert not {
        name for name in imported if any(name.startswith(bad) for bad in forbidden)
    }


def test_consuming_the_real_store_writes_nothing() -> None:
    """Read the real database, consume the real (unclosed) lifecycle, prove no write."""
    db = Path("data/sigforge.db")
    if not db.is_file():
        pytest.skip("real runtime database is absent in this checkout")
    before = (
        db.stat().st_mtime_ns,
        hashlib.sha256(db.read_bytes()).hexdigest(),
        db.stat().st_size,
    )
    repo = Repository(db)
    fills = read_fill_truths(repo, SYMBOL)
    assert [fill.fill_id for fill in fills]  # the two historical entries exist
    result = consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=[fill.fill_id for fill in fills],
    )
    assert result.status == STATUS_NOT_ELIGIBLE
    assert result.sample is None
    after = (
        db.stat().st_mtime_ns,
        hashlib.sha256(db.read_bytes()).hexdigest(),
        db.stat().st_size,
    )
    assert before == after


def test_consumption_leaves_no_new_files_behind(tmp_path, monkeypatch) -> None:
    """The producer boundary is pure: consume a complete fixture lifecycle."""
    monkeypatch.chdir(tmp_path)
    fills = [
        _measured("e1", bps="1.5"),
        _measured("x1", side="sell", ts=EXIT_TS, price="101", bps="2.5"),
    ]
    before = set(tmp_path.rglob("*"))
    consume_lifecycle(
        fills=fills,
        binding=_binding(),
        entry_fill_ids=["e1"],
        exit_fill_ids=["x1"],
        funding=_authoritative_funding(),
    )
    assert set(tmp_path.rglob("*")) == before


def test_lifecycle_identity_is_not_position_id() -> None:
    """A symbol-level positions.position_id can never name a lifecycle."""
    result = _complete_lifecycle()
    assert result.sample is not None
    identity = result.sample.lifecycle_identity
    assert identity.entry_components == ("e1",)
    assert identity.exit_components == ("x1",)
    assert not hasattr(identity, "position_id")
    assert result.lifecycle.grouping_rule_ref == "runtime-fill-pairing-v1"


def test_runtime_columns_are_what_the_bridge_reads() -> None:
    """The reader consumes the real 16-column schema (observed, not assumed)."""
    db = Path("data/sigforge.db")
    if not db.is_file():
        pytest.skip("real runtime database is absent in this checkout")
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(execution_fills)")}
    assert {
        "venue_trade_id",
        "venue_filled_at",
        "fee_source",
        "arrival_bbo_observation_id",
        "arrival_bbo_received_at",
        "arrival_slippage_bps",
    }.issubset(columns)
    assert datetime.now(timezone.utc).tzinfo is not None
