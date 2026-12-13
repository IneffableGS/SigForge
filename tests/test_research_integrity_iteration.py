"""Synthetic, offline boundary tests. No trial, trade or cash evidence."""
from decimal import Decimal

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application.economic_lifecycle import build_sample_from_fills
from sigforge.contracts.funding_semantics import FundingStatus, summarize_funding_window
from sigforge.layer7_evolution.research.validation_diagnostics import (
    compute_dsr_diagnostic,
    dsr_was_evaluated,
)
from tests.test_hg13_economic_lifecycle import BINDING, NO_COST, _fill
from tests.test_research_comparability import _result, _save


def test_portfolio_comparison_checks_request_and_effective_config(tmp_path):
    from datetime import datetime, timezone

    from sigforge.layer7_evolution.research import stat_arb_portfolio_job as job
    from tests.research_fixtures import build_research_store

    build_research_store(tmp_path)
    records = []
    for z in (2.0, 2.5):
        req = ra.submit("stat_arb_portfolio", tmp_path, {
            "name": f"fixture {z}", "start": "2022-01-01", "end": "2023-06-30",
            "universe_top_n": 4, "train_window": 90, "test_window": 60,
            "max_pairs": 3, "entry_z": z, "submitted_by": "researcher",
        }, now=datetime(2023, 7, 12, tzinfo=timezone.utc))
        result, _ = job.run_spec(tmp_path, req["record_id"], req["name"], req["spec"], req["spec_sha256"])
        records.append(result)
    ids = [r["record_id"] for r in records]
    _save(tmp_path, *records)
    baseline = ra.evaluate_pbo_for_records(tmp_path, ids, n_blocks=4)
    assert baseline["aligned_periods"] == len(records[0]["periods"]), baseline
    legacy = dict(records[1])
    legacy.pop("selection_policy")
    _save(tmp_path, legacy)
    assert ra.evaluate_pbo_for_records(tmp_path, ids, n_blocks=4)["reason"].startswith(
        "UNVERIFIED_SELECTION_POLICY"
    )
    records[1]["spec"]["entry_z"] += 1
    _save(tmp_path, *records)
    d = ra.evaluate_pbo_for_records(tmp_path, ids, n_blocks=4)
    assert d["reason"].startswith("EFFECTIVE_SPEC_MISMATCH") and d["pbo"] is None


def test_duplicate_pair_spec_across_hash_encodings(tmp_path):
    import hashlib

    from sigforge.core.canonical_json import canonical_json

    a = _result("A", "periods")
    native = {k: v for k, v in a["spec"].items() if k != "funding_modeled"}
    b = dict(a, record_id="B", spec_sha256=hashlib.sha256(canonical_json(native).encode()).hexdigest())
    _save(tmp_path, a, b)
    result = ra.evaluate_pbo_for_records(tmp_path, ["A", "B"], n_blocks=4)
    assert "DUPLICATE_CONFIG" in result.get("reason", "")


def test_partial_exit_before_final_entry_preserves_positive_inventory():
    entry = [_fill("e"), _fill("late", ts="2026-01-01T00:02:00Z")]
    exits = [_fill("x", side="sell", amount="1", ts="2026-01-01T00:01:00Z"),
             _fill("y", side="sell", amount="3", ts="2026-01-01T00:03:00Z")]
    result = build_sample_from_fills(entry_fills=entry, exit_fills=exits, binding=BINDING, **NO_COST)
    assert result.net_pnl == Decimal("-0.55")
    with pytest.raises(ValueError):
        build_sample_from_fills(entry_fills=entry, exit_fills=[
            _fill("x", side="sell", amount="3", ts="2026-01-01T00:01:00Z"),
            _fill("y", side="sell", amount="1", ts="2026-01-01T00:03:00Z"),
        ], binding=BINDING, **NO_COST)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_fill_cannot_enter_arithmetic(value):
    with pytest.raises(ValueError):
        _fill("x", fee=value)


@pytest.mark.parametrize("bounds", [(False, 10), (0, 10.5), (0, float("nan"))])
def test_invalid_window_boundaries_rejected(bounds):
    with pytest.raises(ValueError):
        summarize_funding_window([(0, 1)], *bounds)


def test_offsetting_payments_are_not_zero_rates():
    result = summarize_funding_window([(0, .01), (100, -.01)], 0, 200)
    assert result.total_rate == 0
    assert result.status == FundingStatus.OBSERVED


@pytest.mark.parametrize("rows", [
    [(0, .01), (0, .02)], [(0, .01), (0, .01)],
    [(0, float("nan"))], [(0, float("inf"))], [(0.5, .01)], [(0, True)],
])
def test_conflicting_or_invalid_funding_is_not_cash(rows):
    with pytest.raises(ValueError):
        summarize_funding_window(rows, 0, 100)


@pytest.mark.parametrize("case", ["side", "symbol", "negative", "zero_exit", "duplicate", "reversed"])
def test_impossible_fill_group_cannot_be_complete(case):
    entries = [_fill("a"), _fill("b")]
    exits = [_fill("x", side="sell", amount="4")]
    if case == "side":
        exits = [_fill("x", side="buy", amount="4")]
    elif case == "symbol":
        exits = [_fill("x", symbol="OTHER", side="sell", amount="4")]
    elif case == "negative":
        entries = [_fill("a", amount="-1"), _fill("b", amount="5")]
    elif case == "zero_exit":
        exits = [_fill("x", side="sell", amount="4", price="0")]
    elif case == "duplicate":
        entries = [entries[0], entries[0]]
    elif case == "reversed":
        exits = [_fill("x", ts="2025-12-31T23:59:59Z", side="sell", amount="4")]
    if case == "zero_exit":
        # HG-13 preserves zero-valued degenerate legs as INVALID.
        result = build_sample_from_fills(entry_fills=entries, exit_fills=exits, binding=BINDING, **NO_COST)
        assert result.state == "INVALID" and result.net_pnl is None
        return
    with pytest.raises(ValueError):
        build_sample_from_fills(entry_fills=entries, exit_fills=exits, binding=BINDING, **NO_COST)


@pytest.mark.parametrize("shape,field,value", [
    ("daily_pnl", "config_snapshot", {"exec_timeframe_minutes": 60}),
    ("daily_pnl", "symbol", "ETHUSDT"),
    ("daily_pnl", "timeframe_minutes", 30),
    ("weeks", "summary", {"weeks": 31}),
    ("periods", "summary", {"periods": 40}),
])
def test_conflicting_output_vs_spec_rejected(tmp_path, shape, field, value):
    a = _result("A", shape)
    b = _result("B", shape)
    b[field] = value
    _save(tmp_path, a, b)
    result = ra.evaluate_pbo_for_records(tmp_path, ["A", "B"], n_blocks=4)
    assert result["status"] == "NOT_EVALUABLE"
    assert result["pbo"] is None


def test_pair_edited_after_computation(tmp_path):
    a = _result("A", "periods")
    b = _result("B", "periods")
    b["spec"]["entry_z"] += 2
    _save(tmp_path, a, b)
    assert ra.evaluate_pbo_for_records(tmp_path, ["A", "B"], n_blocks=4)["pbo"] is None


def test_dsr_status_checks_source_and_scope():
    valid = compute_dsr_diagnostic([.1, -.2, .3, -.05], number_of_trials=3)
    assert dsr_was_evaluated(valid)
    for k, v in [("authorizes_orders", True), ("trial_count_source", "UNKNOWN"),
                 ("diagnostic_only", False), ("stat_kind", "FORMAL"), ("trial_count_source", [])]:
        assert not dsr_was_evaluated({**valid, k: v})


def test_distinct_cash_and_slippage_math():
    sample = build_sample_from_fills(entry_fills=[_fill("a", price="101")],
                                     exit_fills=[_fill("b", side="sell", price="109")],
                                     binding=BINDING, **NO_COST)
    assert sample.gross_pnl == Decimal("16")
    assert sample.net_pnl == Decimal("15.65")

