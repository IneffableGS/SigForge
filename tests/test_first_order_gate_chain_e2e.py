from __future__ import annotations

from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.application.first_order_authorization import (
    evaluate_first_order_authorization,
)
from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.gate import AlphaGate


def _live_app():
    gate = AlphaGate(AlphaSettings(enabled=True, min_edge_bps=8.0))
    return SimpleNamespace(mode="live", alpha_gate=gate, settings=None)


def _forecast(direction_prob=0.9, confidence=0.9):
    return SimpleNamespace(
        direction_prob=direction_prob,
        confidence=confidence,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )


def test_live_missing_authority_blocks_before_proposal():
    result = run_alpha_gate(
        _live_app(),
        "SOL/USDT",
        _forecast(),
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False
    assert "measured edge" in result.reason


def test_ops_gate_false_blocks_first_order_authorization():
    checks = {
        "production_config_valid": True,
        "credentials_valid": True,
        "clock_heartbeat_valid": True,
        "data_isolation_valid": True,
        "universe_valid": True,
        "l1_data_valid": True,
        "l2_sol_evidence_valid": True,
        "l2_calibration_valid": True,
        "measured_edge_valid": True,
        "measured_edge_ge_min": True,
        "alpha_authority_enhance_active": True,
        "l4_decision_non_hold": True,
        "direction_consistent": True,
        "ops_gate_go": False,
        "venue_gate_pass": True,
        "truth_verified": True,
        "reconciliation_pass": True,
        "risk_trusted_allow": True,
        "kill_switch_normal": True,
        "flatten_inactive": True,
        "hitl_preflight_pass": True,
        "no_pending_approval_conflict": True,
        "ledger_provenance_complete": True,
        "force_open_false": True,
        "auto_confirm_false": True,
    }
    result = evaluate_first_order_authorization(checks)
    assert result.verdict == "NOT_READY"
    assert any("ops_gate_go" in reason for reason in result.reasons)

