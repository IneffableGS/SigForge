from __future__ import annotations

from pathlib import Path

from sigforge.application.candidate_first_order_preflight import (
    first_order_preflight_from_candidate,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.paper_live_gap import build_paper_live_gap_report
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _candidate(*, certified: bool = True) -> FirstOrderCandidate:
    return FirstOrderCandidate(
        symbol="SOL/USDT",
        horizon=12,
        direction="long",
        strategy_id="s1",
        model_id="m1",
        gross_edge_bps=40.0,
        tca_bps=18.0,
        net_edge_bps=22.0,
        ci_low_bps=24.0,
        certified=certified,
        evidence_fingerprint="fp1",
        liquidity_available=True,
        venue_feasible=True,
        risk_approved=True,
        safety_approved=True,
        hitl_ready=True,
    )


def test_candidate_preflight_fail_closed_on_none() -> None:
    res = first_order_preflight_from_candidate(None, min_edge_bps=22.0)
    assert res.passed is False
    assert "no certified executable candidate" in res.reason


def test_candidate_preflight_rejects_uncertified() -> None:
    res = first_order_preflight_from_candidate(
        _candidate(certified=False), min_edge_bps=22.0
    )
    assert res.passed is False


def test_candidate_preflight_passes_when_eligible() -> None:
    res = first_order_preflight_from_candidate(_candidate(), min_edge_bps=22.0)
    assert res.passed is True


def test_execution_gap_empty_ledger(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "exec_gap.db")
    report = build_execution_gap_report(ledger)
    assert report.count == 0
    assert report.mean_gap_bps is None


def test_execution_gap_counts_rows(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "exec_gap2.db")
    ledger.append(
        trace_id="t1",
        symbol="SOL/USDT",
        kind="execution_gap",
        payload={"gap_bps": 5.0},
    )
    report = build_execution_gap_report(ledger)
    assert report.count == 1
    assert report.mean_gap_bps == 5.0


def test_paper_live_gap_empty_ledger(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "plg.db")
    report = build_paper_live_gap_report(ledger, window="30d")
    assert report.symbols == []


def test_paper_live_gap_aggregates(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "plg2.db")
    ledger.append(
        trace_id="t1",
        symbol="SOL/USDT",
        kind="paper_alpha",
        payload={"excess_alpha_bps": 10.0},
    )
    ledger.append(
        trace_id="t2",
        symbol="SOL/USDT",
        kind="live_alpha",
        payload={"excess_alpha_bps": 4.0},
    )
    report = build_paper_live_gap_report(ledger, window="30d")
    assert len(report.symbols) == 1
    assert report.symbols[0].paper_n == 1
    assert report.symbols[0].live_n == 1
    assert report.symbols[0].alpha_delta_bps == 6.0
