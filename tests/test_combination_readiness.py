"""Wave M Phase 5 - Production Alpha Combination Readiness Gate.

Read-only layered readiness (TECHNICAL / EVIDENCE / OPERATIONAL / PRODUCTION
ENABLEMENT). Default = current system reality -> PRODUCTION BLOCKED. Never
derives expected_edge_bps; combined_score never becomes an edge.
"""

from __future__ import annotations

import argparse

import pytest

from sigforge.cli.admin import cmd_alpha_combination_readiness
from sigforge.layer7_evolution.alpha.combination_readiness import (
    CombinationReadinessReport,
    evaluate_combination_readiness,
)


def _code_ok() -> dict:
    return {
        "combination_core_ok": True,
        "decision_context_ok": True,
        "weight_wiring_ok": True,
        "comparison_ok": True,
    }


def test_all_green_full_ready() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.technically_ready is True
    assert report.evidence_ready is True
    assert report.operationally_ready is True
    assert report.production_enablement_ready is True


def test_default_fail_closed() -> None:
    report = evaluate_combination_readiness()
    assert report.technically_ready is False
    assert report.production_enablement_ready is False
    assert report.reasons


def test_code_flag_missing_cascades() -> None:
    flags = _code_ok()
    flags["weight_wiring_ok"] = False
    report = evaluate_combination_readiness(
        **flags,
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.technically_ready is False
    assert report.evidence_ready is False
    assert report.production_enablement_ready is False


def test_test_fixture_evidence_not_production() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="test_fixture",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="enhance",
    )
    assert report.evidence_ready is False
    assert report.production_enablement_ready is False
    assert any("test_fixture" in r or "test evidence" in r for r in report.reasons)


def test_evidence_source_none_blocks() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=False,
        evidence_source="none",
        multi_alpha_count=0,
    )
    assert report.evidence_ready is False
    assert report.production_enablement_ready is False
    assert any("evidence" in r for r in report.reasons)


def test_insufficient_multi_alpha_count_blocks_evidence() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=1,
        min_evidence_alphas=2,
    )
    assert report.evidence_ready is False
    assert any("multi" in r or "2" in r for r in report.reasons)


def test_approval_missing_blocks_operational() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=False,
        integration_mode="enhance",
    )
    assert report.evidence_ready is True
    assert report.operationally_ready is False
    assert any("approval" in r for r in report.reasons)


def test_audit_only_blocks_operational() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="audit_only",
    )
    assert report.operationally_ready is False
    assert any("enhance" in r for r in report.reasons)


def test_no_expected_edge_bps_in_output() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="enhance",
    )
    payload = report.to_dict()
    assert "expected_edge_bps" not in payload
    assert "edge_bps" not in payload
    # combined_score / factor / IC / confidence never appear as an edge source
    assert report.combination_evidence.get("edge_source") is None


def test_current_system_reality_blocked() -> None:
    """Code complete; no real multi-alpha evidence; no approval; audit_only."""
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=False,
        evidence_source="none",
        multi_alpha_count=0,
        human_approved=False,
        integration_mode="audit_only",
    )
    assert report.technically_ready is True
    assert report.evidence_ready is False
    assert report.operationally_ready is False
    assert report.production_enablement_ready is False
    assert any("BLOCKED" in r for r in report.reasons)


def test_to_dict_serializable() -> None:
    report = evaluate_combination_readiness(
        **_code_ok(),
        evidence_present=True,
        evidence_source="real_validated",
        multi_alpha_count=2,
        human_approved=True,
        integration_mode="enhance",
    )
    payload = report.to_dict()
    assert payload["production_enablement_ready"] is True
    assert payload["technically_ready"] is True


def test_cli_defaults_report_blocked(capsys) -> None:
    args = argparse.Namespace(
        evidence_source="none",
        multi_alpha_count=0,
        approved=False,
        integration_mode="audit_only",
        json=True,
    )
    rc = cmd_alpha_combination_readiness(args)
    assert rc == 1
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["technically_ready"] is True
    assert payload["production_enablement_ready"] is False


def test_cli_explicit_real_evidence_approved_enhance_ready(capsys) -> None:
    args = argparse.Namespace(
        evidence_source="real_validated",
        multi_alpha_count=2,
        approved=True,
        integration_mode="enhance",
        json=True,
    )
    rc = cmd_alpha_combination_readiness(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["production_enablement_ready"] is True
