"""HG-13 lifecycle construction + event partition tests (C4).

Proves VWAP/quantity/fee aggregation, the four-state decisions, the partition
proof and that no cost policy is invented where the runtime store has no data.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.economic_lifecycle import (
    REASON_INVALID_QTY,
    REASON_MISSING_FEE,
    REASON_MISSING_FUNDING,
    REASON_MISSING_SLIPPAGE,
    REASON_PARTIAL_CLOSE,
    REASON_UNCLOSED_LIFECYCLE,
    RUNTIME_FILL_PAIRING_RULE,
    FillLegSpec,
    RealFill,
    SampleBinding,
    build_sample_from_fills,
    build_samples_and_partition,
    build_sequence_from_fills,
    group_fills_chronologically,
    parse_execution_fill,
    source_is_monotonic,
)

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
BINDING = SampleBinding(
    research_unit_ref="RG-HG13-C4",
    lock_sha256=H1,
    dataset_identity_fingerprint=H2,
    hypothesis_identity_fingerprint=H3,
)
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _fill(
    fill_id: str,
    *,
    side: str = "buy",
    amount: str = "2",
    price: str = "100",
    ts: str = "2026-01-01T00:00:00+00:00",
    fee: str | None = "0.1",
    symbol: str = "SOLUSDT",
) -> RealFill:
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": symbol,
            "side": side,
            "amount": amount,
            "price": price,
            "filled_at": ts,
            "fee_usdt": fee,
        }
    )


# ---------------------------------------------------------------------------
# parsing / aggregation
# ---------------------------------------------------------------------------


def test_parse_fill_normalizes_timestamp_and_decimals() -> None:
    fill = _fill("f1")
    assert fill.filled_at == "2026-01-01T00:00:00.000000Z"
    assert fill.amount == Decimal("2")
    assert fill.fee_usdt == Decimal("0.1")


@pytest.mark.parametrize(
    "row",
    [
        {"fill_id": "", "symbol": "S", "side": "buy", "amount": "1", "price": "1", "filled_at": "2026-01-01T00:00:00Z"},
        {"fill_id": "f", "symbol": "S", "side": "sideways", "amount": "1", "price": "1", "filled_at": "2026-01-01T00:00:00Z"},
        {"fill_id": "f", "symbol": "S", "side": "buy", "amount": "x", "price": "1", "filled_at": "2026-01-01T00:00:00Z"},
        {"fill_id": "f", "symbol": "S", "side": "buy", "amount": "1", "price": "1", "filled_at": "2026-01-01T00:00:00"},
    ],
)
def test_malformed_fills_are_rejected(row: dict) -> None:
    with pytest.raises(ValueError):
        parse_execution_fill(row)


def test_float_fill_values_are_rejected() -> None:
    with pytest.raises(ValueError):
        parse_execution_fill(
            {
                "fill_id": "f", "symbol": "S", "side": "buy",
                "amount": 1.5, "price": "1", "filled_at": "2026-01-01T00:00:00Z",
            }
        )


def test_multi_fill_leg_aggregates_by_vwap_qty_and_fee() -> None:
    entry = [
        _fill("f1", amount="1", price="100", fee="0.05"),
        _fill("f2", amount="3", price="200", fee="0.15"),
    ]
    exit_ = [_fill("f3", side="sell", amount="4", price="220", fee="0.20")]
    sample = build_sample_from_fills(
        entry_fills=entry, exit_fills=exit_, binding=BINDING, **NO_COST
    )
    assert sample.state == "COMPLETE"
    # VWAP = (1*100 + 3*200) / 4 = 175
    assert sample.entry_event.price_vwap == Decimal("175")
    assert sample.entry_event.qty == Decimal("4")
    assert sample.entry_event.components == ("f1", "f2")
    assert sample.fee == Decimal("0.40")  # 0.05 + 0.15 + 0.20
    assert sample.entry_notional == Decimal("700")
    assert sample.gross_pnl == Decimal("180")  # (220-175)*4
    assert sample.net_pnl == Decimal("179.45")  # 180 - 0.40 - 0.10 - 0.05
    assert sample.net_bps > 0


def test_event_timestamps_use_min_entry_and_max_exit() -> None:
    entry = [
        _fill("f1", ts="2026-01-01T00:00:00Z"),
        _fill("f2", ts="2026-01-01T02:00:00Z"),
    ]
    exit_ = [
        _fill("f3", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("f4", side="sell", ts="2026-01-01T08:00:00Z"),
    ]
    sample = build_sample_from_fills(
        entry_fills=entry, exit_fills=exit_, binding=BINDING, **NO_COST
    )
    assert sample.entry_event.event_ts == "2026-01-01T00:00:00.000000Z"
    assert sample.exit_event is not None
    assert sample.exit_event.event_ts == "2026-01-01T08:00:00.000000Z"


def test_short_direction_inverts_pnl() -> None:
    entry = [_fill("f1", side="sell", price="200")]
    exit_ = [_fill("f2", side="buy", price="190")]
    sample = build_sample_from_fills(
        entry_fills=entry, exit_fills=exit_, binding=BINDING, **NO_COST
    )
    assert sample.lifecycle_identity.side == "short"
    assert sample.gross_pnl == Decimal("20")  # (200-190)*2


# ---------------------------------------------------------------------------
# state decisions
# ---------------------------------------------------------------------------


def test_unclosed_lifecycle_is_excluded_not_dropped() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1")], exit_fills=[], binding=BINDING, **NO_COST
    )
    assert sample.state == "EXCLUDE"
    assert sample.reason_code == REASON_UNCLOSED_LIFECYCLE
    assert sample.exit_event is None


def test_partial_close_is_excluded() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1", amount="2")],
        exit_fills=[_fill("f2", side="sell", amount="1")],
        binding=BINDING,
        **NO_COST,
    )
    assert sample.state == "EXCLUDE"
    assert sample.reason_code == REASON_PARTIAL_CLOSE


def test_zero_quantity_is_invalid() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1", amount="0")],
        exit_fills=[_fill("f2", side="sell", amount="0")],
        binding=BINDING,
        **NO_COST,
    )
    assert sample.state == "INVALID"
    assert sample.reason_code == REASON_INVALID_QTY


def test_missing_fee_is_fail_and_not_exclude() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1", fee=None)],
        exit_fills=[_fill("f2", side="sell", price="105", fee="0.1")],
        binding=BINDING,
        **NO_COST,
    )
    assert sample.state == "FAIL"
    assert REASON_MISSING_FEE in sample.reason_code
    assert sample.state != "EXCLUDE"


def test_missing_funding_and_slippage_are_fail_with_reason_codes() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1")],
        exit_fills=[_fill("f2", side="sell", price="105")],
        binding=BINDING,
    )
    assert sample.state == "FAIL"
    assert REASON_MISSING_FUNDING in sample.reason_code
    assert REASON_MISSING_SLIPPAGE in sample.reason_code


def test_cost_inputs_are_never_invented() -> None:
    """No slippage/funding model exists in the runtime store: without a declared
    model the sample cannot become COMPLETE."""
    without = build_sample_from_fills(
        entry_fills=[_fill("f1")],
        exit_fills=[_fill("f2", side="sell", price="105")],
        binding=BINDING,
    )
    assert without.state == "FAIL"
    assert without.net_pnl is None
    assert without.net_bps is None


def test_grouping_rule_is_declared_in_the_lifecycle_identity() -> None:
    sample = build_sample_from_fills(
        entry_fills=[_fill("f1")],
        exit_fills=[_fill("f2", side="sell", price="105")],
        binding=BINDING,
        **NO_COST,
    )
    assert sample.lifecycle_identity.lifecycle_grouping_rule_ref == RUNTIME_FILL_PAIRING_RULE


# ---------------------------------------------------------------------------
# grouping rule
# ---------------------------------------------------------------------------


def test_chronological_grouping_pairs_buy_then_sell() -> None:
    fills = [
        _fill("e1", ts="2026-01-01T00:00:00Z"),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("e2", ts="2026-01-02T00:00:00Z"),
        _fill("x2", side="sell", ts="2026-01-02T06:00:00Z"),
    ]
    specs = group_fills_chronologically(fills)
    assert [s.entry_fill_ids for s in specs] == [("e1",), ("e2",)]
    assert [s.exit_fill_ids for s in specs] == [("x1",), ("x2",)]


def test_chronological_grouping_keeps_unclosed_buy_as_exclude_lifecycle() -> None:
    specs = group_fills_chronologically([_fill("e1")])
    assert len(specs) == 1
    assert specs[0].entry_fill_ids == ("e1",)
    assert specs[0].exit_fill_ids == ()


def test_monotonic_source_detection() -> None:
    good = [_fill("a", ts="2026-01-01T00:00:00Z"), _fill("b", ts="2026-01-01T01:00:00Z")]
    bad = [_fill("a", ts="2026-01-01T02:00:00Z"), _fill("b", ts="2026-01-01T01:00:00Z")]
    assert source_is_monotonic(good) is True
    assert source_is_monotonic(bad) is False


# ---------------------------------------------------------------------------
# partition proof + sequence
# ---------------------------------------------------------------------------


def test_partition_proof_counts_consumed_and_excluded() -> None:
    fills = [
        _fill("e1", ts="2026-01-01T00:00:00Z"),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("e2", ts="2026-01-02T00:00:00Z"),  # unclosed -> EXCLUDE
    ]
    legs = [
        FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),
        FillLegSpec(entry_fill_ids=("e2",), **NO_COST),
    ]
    samples, proof = build_samples_and_partition(fills=fills, legs=legs, binding=BINDING)
    assert [s.state for s in samples] == ["COMPLETE", "EXCLUDE"]
    assert proof.total_source_events == 3
    assert proof.consumed_events == 2
    assert proof.excluded_events == 1
    assert proof.ok


def test_partition_proof_flags_orphan_and_duplicate_fills() -> None:
    fills = [
        _fill("e1", ts="2026-01-01T00:00:00Z"),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("orphan", ts="2026-01-03T00:00:00Z"),
    ]
    legs = [FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST)]
    _samples, proof = build_samples_and_partition(fills=fills, legs=legs, binding=BINDING)
    assert proof.orphan_events == ("orphan",)
    assert not proof.ok

    duplicated = [
        FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),
        FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),
    ]
    _s2, proof2 = build_samples_and_partition(
        fills=fills[:2], legs=duplicated, binding=BINDING
    )
    assert proof2.duplicated_events == ("e1", "x1")


def test_duplicate_fill_id_in_source_is_rejected() -> None:
    fills = [_fill("dup", ts="2026-01-01T00:00:00Z"), _fill("dup", ts="2026-01-01T01:00:00Z")]
    with pytest.raises(ValueError):
        build_samples_and_partition(
            fills=fills,
            legs=[FillLegSpec(entry_fill_ids=("dup",), **NO_COST)],
            binding=BINDING,
        )


def test_missing_fill_reference_is_rejected() -> None:
    with pytest.raises(ValueError):
        build_samples_and_partition(
            fills=[_fill("e1")],
            legs=[FillLegSpec(entry_fill_ids=("nope",), **NO_COST)],
            binding=BINDING,
        )


def test_sequence_from_fills_blocks_on_orphaned_events() -> None:
    fills = [
        _fill("e1", ts="2026-01-01T00:00:00Z"),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("orphan", ts="2026-01-03T00:00:00Z"),
    ]
    legs = [FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST)]
    sequence, samples = build_sequence_from_fills(
        fills=fills, legs=legs, binding=BINDING, research_run_id=H1
    )
    assert len(samples) == 1
    assert sequence.blocked is True
    assert sequence.samples == ()


def test_sequence_from_fills_is_canonical_when_clean() -> None:
    fills = [
        _fill("e1", ts="2026-01-01T00:00:00Z"),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z"),
        _fill("e2", ts="2026-01-02T00:00:00Z"),
        _fill("x2", side="sell", ts="2026-01-02T06:00:00Z"),
    ]
    legs = [
        FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),
        FillLegSpec(entry_fill_ids=("e2",), exit_fill_ids=("x2",), **NO_COST),
    ]
    sequence, _samples = build_sequence_from_fills(
        fills=fills, legs=legs, binding=BINDING, research_run_id=H1
    )
    assert sequence.blocked is False
    assert sequence.complete_count == 2
    assert sequence.state_counts["COMPLETE"] == 2
