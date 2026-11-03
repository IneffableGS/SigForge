"""F3: Ops Gate Phase 2 verification (capital + soak gates)."""

from __future__ import annotations

from types import SimpleNamespace

from sigforge.layer7_evolution.alpha.ops_gate import (
    OpsCheck,
    OpsGateResult,
    _phase2_result,
    evaluate_ops_gate_phased,
)


def _base_go() -> OpsGateResult:
    return OpsGateResult(verdict="go", checks=[], reason="base go")


def _base_phase2_pass() -> OpsGateResult:
    return OpsGateResult(
        verdict="go",
        checks=[
            OpsCheck(key="samples", status="pass", value=50, threshold=50, message="samples ok"),
            OpsCheck(key="soak", status="pass", value=14.0, threshold=14.0, message="soak ok"),
        ],
        reason="base pass",
        live_count=50,
        total_count=50,
        soak_days=14.0,
    )


def test_phase2_capital_gate_blocks() -> None:
    result = _phase2_result(
        _base_go(),
        emergency_active=False,
        capital_configured=False,
        phase2_min_soak_days=4,
    )
    assert result.verdict == "no_go"
    assert any(
        c.key == "capital_thin_limits" and c.status == "fail" for c in result.checks
    )


def test_phase2_soak_gate_blocks() -> None:
    base = OpsGateResult(
        verdict="no_go",
        checks=[
            OpsCheck(
                key="soak",
                status="fail",
                value=2,
                threshold=4,
                message="soak days below target",
            )
        ],
        reason="soak not ready",
    )
    result = _phase2_result(
        base,
        emergency_active=False,
        capital_configured=True,
        phase2_min_soak_days=4,
    )
    assert result.verdict == "no_go"
    assert any(c.key == "soak" and c.status == "fail" for c in result.checks)


def test_phase_all_evaluates_both(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.layer7_evolution.alpha.ops_gate.evaluate_ops_gate",
        lambda *a, **k: _base_phase2_pass(),
    )
    settings = SimpleNamespace(soak_days_target=4)

    # capital not configured -> Phase 2 no_go -> overall no_go
    result = evaluate_ops_gate_phased(
        ledger=None,
        alpha_settings=settings,
        emergency_active=False,
        capital_configured=False,
        phase="all",
    )
    assert result.phase1.verdict == "go"
    assert result.phase2.verdict == "no_go"
    assert result.verdict == "no_go"

    # capital configured + base go -> both pass -> go
    ok = evaluate_ops_gate_phased(
        ledger=None,
        alpha_settings=settings,
        emergency_active=False,
        capital_configured=True,
        phase="all",
    )
    assert ok.phase1.verdict == "go"
    assert ok.phase2.verdict == "go"
    assert ok.verdict == "go"


def test_phase1_short_circuit_disabled_phase2(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.layer7_evolution.alpha.ops_gate.evaluate_ops_gate",
        lambda *a, **k: _base_phase2_pass(),
    )
    result = evaluate_ops_gate_phased(
        ledger=None,
        alpha_settings=SimpleNamespace(soak_days_target=4),
        emergency_active=True,
        capital_configured=True,
        phase=1,
    )
    assert result.phase2.verdict == "disabled"
    assert result.verdict == "no_go"
