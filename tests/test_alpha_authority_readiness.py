"""Wave K Phase 5 - Production Alpha Decision Authority Readiness Gate.

Read-only assessment. Four levels: TECHNICALLY / EVIDENCE / OPERATIONALLY /
PRODUCTION ENABLEMENT. ``expected_edge_bps=None`` (or test-fixture provenance)
must NEVER be certified as production edge.
"""

from __future__ import annotations

import argparse

import pytest

from sigforge.cli.admin import cmd_alpha_authority_readiness
from sigforge.layer7_evolution.alpha.readiness_authority import (
    AuthorityReadinessReport,
    evaluate_authority_readiness,
)


def _code_ok() -> dict:
    return {
        "state_machine_complete": True,
        "resolver_gating_ok": True,
        "gate_consumer_ok": True,
        "audit_binding_ok": True,
        "comparison_ok": True,
        "fail_closed_ok": True,
        "default_path_zero_change": True,
        "frozen_zone_zero_diff": True,
        "canonical_hygiene_ok": True,
    }


def test_all_green_full_ready() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.technically_ready is True
    assert report.evidence_ready is True
    assert report.operationally_ready is True
    assert report.production_enablement_ready is True


def test_edge_none_blocks_evidence_and_production() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=None,
        edge_provenance="none",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.technically_ready is True
    assert report.evidence_ready is False
    assert report.operationally_ready is False
    assert report.production_enablement_ready is False
    assert any("expected_edge_bps" in r for r in report.reasons)
    assert any("BLOCKED" in r for r in report.reasons)


def test_test_fixture_edge_not_production_evidence() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="test_fixture",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.evidence_ready is False
    assert report.production_enablement_ready is False
    assert any("test_fixture" in r or "test evidence" in r for r in report.reasons)


def test_edge_below_min_edge_bps_not_evidence() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=3.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.evidence_ready is False
    assert any("min_edge_bps" in r for r in report.reasons)


def test_approval_missing_blocks_operational() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="real_validated",
        human_approved=False,
        integration_mode="enhance",
    )
    assert report.evidence_ready is True
    assert report.operationally_ready is False
    assert report.production_enablement_ready is False
    assert any("approval" in r for r in report.reasons)


def test_audit_only_blocks_operational() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="audit_only",
    )
    assert report.evidence_ready is True
    assert report.operationally_ready is False
    assert any("enhance" in r for r in report.reasons)


def test_any_code_flag_false_cascades() -> None:
    flags = _code_ok()
    flags["resolver_gating_ok"] = False
    report = evaluate_authority_readiness(
        **flags,
        expected_edge_bps=12.5,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.technically_ready is False
    assert report.evidence_ready is False
    assert report.operationally_ready is False
    assert report.production_enablement_ready is False


def test_fail_closed_defaults() -> None:
    report = evaluate_authority_readiness()
    assert report.technically_ready is False
    assert report.production_enablement_ready is False
    assert report.reasons


def test_current_system_reality_is_blocked() -> None:
    """The REAL system state: code complete, but no production edge, no
    approval, audit_only. Must be TECHNICALLY ready and BLOCKED for production."""
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=None,
        edge_provenance="none",
        human_approved=False,
        integration_mode="audit_only",
    )
    assert report.technically_ready is True
    assert report.evidence_ready is False
    assert report.operationally_ready is False
    assert report.production_enablement_ready is False
    assert any("expected_edge_bps" in r for r in report.reasons)
    assert any("approval" in r for r in report.reasons)
    assert any("enhance" in r for r in report.reasons)


def test_to_dict_serializable() -> None:
    report = evaluate_authority_readiness(
        **_code_ok(),
        expected_edge_bps=25.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
    )
    payload = report.to_dict()
    assert payload["production_enablement_ready"] is True
    assert payload["edge_bps"] == 25.0
    assert payload["edge_provenance"] == "real_validated"


def test_cli_defaults_report_blocked(capsys) -> None:
    args = argparse.Namespace(
        edge_bps=None,
        edge_source="none",
        approved=False,
        integration_mode="audit_only",
        json=True,
    )
    rc = cmd_alpha_authority_readiness(args)
    assert rc == 1
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["technically_ready"] is True
    assert payload["production_enablement_ready"] is False


def test_cli_explicit_real_edge_approved_enhance_ready(capsys) -> None:
    args = argparse.Namespace(
        edge_bps=25.0,
        edge_source="real_validated",
        approved=True,
        integration_mode="enhance",
        json=True,
    )
    rc = cmd_alpha_authority_readiness(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["production_enablement_ready"] is True
