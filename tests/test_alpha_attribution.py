"""Wave F2: alpha attribution engine - signal/trade/pnl bucketing (read-only)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.attribution import (
    build_alpha_attribution,
)


def _records() -> list[dict]:
    return [
        {
            "trace_id": "t1",
            "payload": {"pnl_pct": 0.02, "alpha_ref": "ob_1"},
        },
        {
            "trace_id": "t2",
            "payload": {"pnl_pct": -0.01, "alpha_ref": "ob_1"},
        },
        {
            "trace_id": "t3",
            "payload": {"pnl_pct": 0.03, "alpha_ref": "ob_2"},
        },
        {
            "trace_id": "t4",
            "payload": {"pnl_pct": 0.05, "alpha_ref": "ob_1"},
        },
        {
            "trace_id": "t5",
            "payload": {"pnl_pct": 0.01},  # no alpha_ref -> unmatched
        },
    ]


def test_bucket_by_alpha_ref() -> None:
    report = build_alpha_attribution(
        _records(), alpha_refs={"ob_1", "ob_2"}
    )
    assert report.total_trades == 5
    assert report.unmatched_trades == 1
    ob1 = report.per_alpha["ob_1"]
    assert ob1.trades == 3
    assert ob1.wins == 2
    assert ob1.total_pnl_pct == round(0.02 - 0.01 + 0.05, 4)
    assert ob1.avg_pnl_pct == round((0.02 - 0.01 + 0.05) / 3, 4)
    assert ob1.win_rate == round(2 / 3, 4)
    ob2 = report.per_alpha["ob_2"]
    assert ob2.trades == 1
    assert ob2.total_pnl_pct == 0.03


def test_fail_closed_with_no_refs() -> None:
    report = build_alpha_attribution(_records(), alpha_refs=set())
    assert report.per_alpha == {}
    assert report.total_trades == 0
    assert any("no alpha refs" in r for r in report.reasons)


def test_skips_non_numeric_pnl() -> None:
    records = [
        {"trace_id": "t1", "payload": {"pnl_pct": 0.01, "alpha_ref": "ob_1"}},
        {"trace_id": "t2", "payload": {"pnl_pct": None, "alpha_ref": "ob_1"}},
    ]
    report = build_alpha_attribution(records, alpha_refs={"ob_1"})
    ob1 = report.per_alpha["ob_1"]
    assert ob1.trades == 1
    assert ob1.total_pnl_pct == 0.01


def test_resolver_closes_trace_to_alpha_ref() -> None:
    records = [
        {
            "trace_id": "t1",
            "payload": {"pnl_pct": 0.02, "correlation_id": "t1"},
        },
        {
            "trace_id": "t2",
            "payload": {"pnl_pct": 0.01},  # no correlation_id -> unresolved
        },
    ]
    report = build_alpha_attribution(
        records,
        alpha_refs={"ob_1"},
        alpha_ref_resolver=lambda cid: "ob_1" if cid == "t1" else None,
    )
    assert report.per_alpha["ob_1"].trades == 1
    assert report.unmatched_trades == 1
    assert report.resolved_count == 1
    assert report.coverage_ratio == round(1 / 2, 4)


def test_resolver_error_fails_closed_to_unmatched() -> None:
    records = [{"trace_id": "t1", "payload": {"pnl_pct": 0.01}}]
    report = build_alpha_attribution(
        records,
        alpha_refs={"ob_1"},
        alpha_ref_resolver=lambda cid: (_ for _ in ()).throw(RuntimeError("ledger down")),
    )
    assert report.per_alpha == {}
    assert report.unmatched_trades == 1
    assert report.coverage_ratio == 0.0
