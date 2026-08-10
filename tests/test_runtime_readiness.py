"""Wave N P5 - Runtime Enablement Readiness Gate (Wave N final).

Shadow runtime enablement layered readiness; Production Decision Authority
explicitly BLOCKED. No expected_edge_bps; no auto-enable.
"""

from __future__ import annotations

import argparse

import pytest

from sigforge.cli.admin import cmd_alpha_runtime_readiness
from sigforge.layer7_evolution.alpha.runtime_readiness import (
    RuntimeEnablementReadinessReport,
    evaluate_runtime_enablement_readiness,
)


def _code_ok() -> dict:
    return {
        "provider_ok": True,
        "shadow_runtime_ok": True,
        "outcome_closure_ok": True,
        "learning_driver_ok": True,
    }


def test_all_green_shadow_enablement_ready_authority_blocked() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=True,
    )
    assert report.technically_ready is True
    assert report.evidence_ready is True
    assert report.operationally_ready is True
    assert report.shadow_runtime_enablement_ready is True
    assert report.decision_authority_enabled is False
    assert any("authority" in r.lower() for r in report.reasons)


def test_default_fail_closed() -> None:
    report = evaluate_runtime_enablement_readiness()
    assert report.technically_ready is False
    assert report.shadow_runtime_enablement_ready is False
    assert report.decision_authority_enabled is False
    assert report.reasons


def test_code_flag_missing_cascades() -> None:
    flags = _code_ok()
    flags["learning_driver_ok"] = False
    report = evaluate_runtime_enablement_readiness(
        **flags,
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=True,
    )
    assert report.technically_ready is False
    assert report.shadow_runtime_enablement_ready is False


def test_test_fixture_evidence_not_production() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="test_fixture",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=True,
    )
    assert report.evidence_ready is False
    assert report.shadow_runtime_enablement_ready is False
    assert any("test_fixture" in r or "test evidence" in r for r in report.reasons)


def test_insufficient_outcomes_blocks_evidence() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=0,
        min_outcomes=1,
    )
    assert report.evidence_ready is False
    assert any("outcome" in r for r in report.reasons)


def test_approval_missing_blocks_operational() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=False,
        profile_enabled=True,
    )
    assert report.evidence_ready is True
    assert report.operationally_ready is False
    assert any("approval" in r for r in report.reasons)


def test_profile_flag_off_blocks_operational() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=False,
    )
    assert report.operationally_ready is False
    assert any("profile" in r for r in report.reasons)


def test_no_expected_edge_bps_in_output() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=True,
    )
    payload = report.to_dict()
    assert "expected_edge_bps" not in payload
    assert "edge_bps" not in payload


def test_current_system_reality_blocked() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="none",
        production_outcomes=0,
        human_approved=False,
        profile_enabled=False,
    )
    assert report.technically_ready is True
    assert report.shadow_runtime_enablement_ready is False
    assert report.decision_authority_enabled is False
    assert any("BLOCKED" in r for r in report.reasons)


def test_to_dict_serializable() -> None:
    report = evaluate_runtime_enablement_readiness(
        **_code_ok(),
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=True,
        profile_enabled=True,
    )
    payload = report.to_dict()
    assert payload["shadow_runtime_enablement_ready"] is True
    assert payload["decision_authority_enabled"] is False


def test_cli_defaults_report_blocked(capsys) -> None:
    args = argparse.Namespace(
        evidence_source="none",
        production_outcomes=0,
        approved=False,
        profile_enabled=False,
        json=True,
    )
    rc = cmd_alpha_runtime_readiness(args)
    assert rc == 1
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["technically_ready"] is True
    assert payload["shadow_runtime_enablement_ready"] is False
    assert payload["decision_authority_enabled"] is False


def test_cli_explicit_shadow_ready_authority_blocked(capsys) -> None:
    args = argparse.Namespace(
        evidence_source="real_validated",
        production_outcomes=10,
        approved=True,
        profile_enabled=True,
        json=True,
    )
    rc = cmd_alpha_runtime_readiness(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["shadow_runtime_enablement_ready"] is True
    assert payload["decision_authority_enabled"] is False
