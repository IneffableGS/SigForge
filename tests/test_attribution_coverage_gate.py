"""D031 batch - P0-G attribution coverage gate tests."""

from __future__ import annotations

import argparse
import json

from sigforge.layer7_evolution.alpha.attribution import (
    AlphaAttributionReport,
    evaluate_attribution_coverage,
)


def _report(
    *,
    total: int = 10,
    resolved: int = 10,
    unmatched: int = 0,
) -> AlphaAttributionReport:
    return AlphaAttributionReport(
        total_trades=total,
        resolved_count=resolved,
        unmatched_trades=unmatched,
        coverage_ratio=round(resolved / total, 4) if total else 0.0,
        per_alpha={},
    )


def test_full_coverage_passes() -> None:
    verdict = evaluate_attribution_coverage(_report())
    assert verdict.passed is True
    assert verdict.coverage_ratio == 1.0
    assert verdict.reasons == ()


def test_partial_coverage_fails_default() -> None:
    verdict = evaluate_attribution_coverage(_report(total=10, resolved=8, unmatched=2))
    assert verdict.passed is False
    assert any("coverage" in r for r in verdict.reasons)


def test_partial_coverage_passes_with_threshold() -> None:
    verdict = evaluate_attribution_coverage(
        _report(total=10, resolved=8, unmatched=2),
        min_coverage=0.7,
        max_unmatched=2,
    )
    assert verdict.passed is True


def test_unmatched_over_tolerance_fails() -> None:
    verdict = evaluate_attribution_coverage(
        _report(total=10, resolved=9, unmatched=1),
        min_coverage=0.5,
        max_unmatched=0,
    )
    assert verdict.passed is False
    assert any("unmatched" in r for r in verdict.reasons)


def test_empty_report_fails_closed() -> None:
    verdict = evaluate_attribution_coverage(_report(total=0, resolved=0))
    assert verdict.passed is False
    assert any("no attributable trades" in r for r in verdict.reasons)


def test_invalid_thresholds_fail_closed() -> None:
    verdict = evaluate_attribution_coverage(
        _report(), min_coverage="not-a-number", max_unmatched=0
    )
    assert verdict.passed is False
    assert any("invalid coverage gate" in r for r in verdict.reasons)


def test_cli_gate_verdict_json(tmp_path, capsys) -> None:
    """CLI reports the coverage gate and fails closed on partial coverage."""
    from sigforge.cli.admin import cmd_alpha_attribution
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    data_dir = tmp_path / "data"
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_ref": "ob_1", "pnl_pct": 0.01},
    )
    ledger.append(
        trace_id="t2",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_pct": -0.01},
    )
    args = argparse.Namespace(
        data_dir=str(data_dir),
        kinds="live_alpha,paper_alpha",
        auto=False,
        json=True,
        min_coverage=1.0,
        max_unmatched=0,
    )
    rc = cmd_alpha_attribution(args)
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["coverage_gate"]["passed"] is False
    assert out["coverage_gate"]["coverage_ratio"] == 0.5
    assert any("coverage" in r for r in out["coverage_gate"]["reasons"])
