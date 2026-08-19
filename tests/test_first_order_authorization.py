from __future__ import annotations

from sigforge.application.first_order_authorization import (
    FirstOrderAuthorizationResult,
    evaluate_first_order_authorization,
)


def _all_true():
    return {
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
        "ops_gate_go": True,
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


def test_all_true_is_ready():
    result = evaluate_first_order_authorization(_all_true())
    assert isinstance(result, FirstOrderAuthorizationResult)
    assert result.verdict == "READY"


def test_any_false_is_not_ready():
    checks = _all_true()
    checks["measured_edge_valid"] = False
    result = evaluate_first_order_authorization(checks)
    assert result.verdict == "NOT_READY"
    assert "measured_edge_valid" in result.reasons[0]


def test_missing_key_is_not_ready():
    checks = _all_true()
    del checks["alpha_authority_enhance_active"]
    result = evaluate_first_order_authorization(checks)
    assert result.verdict == "NOT_READY"


def test_non_bool_value_is_not_ready():
    checks = _all_true()
    checks["truth_verified"] = None
    result = evaluate_first_order_authorization(checks)
    assert result.verdict == "NOT_READY"

