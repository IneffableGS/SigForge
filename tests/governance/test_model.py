from __future__ import annotations

import pytest

from sigforge.governance.model import (
    CheckResult,
    Finding,
    GovernanceReport,
    RunnerError,
    Severity,
    Verdict,
)


def test_verdict_and_severity_values() -> None:
    assert [v.value for v in Verdict] == ["PASS", "FAIL", "PENDING"]
    assert [s.value for s in Severity] == ["BLOCK", "WARN"]


def test_check_result_to_dict() -> None:
    res = CheckResult(
        check_id="demo",
        severity=Severity.BLOCK,
        verdict=Verdict.PASS,
        findings=[Finding("ok", {"n": 1})],
        meta={"m": 2},
        pending_reasons=[],
    )
    d = res.to_dict()
    assert d == {
        "severity": "BLOCK",
        "verdict": "PASS",
        "findings": [{"message": "ok", "evidence": {"n": 1}}],
        "meta": {"m": 2},
        "pending_reasons": [],
    }


def test_report_to_dict() -> None:
    res = CheckResult("demo", Severity.BLOCK, Verdict.PASS)
    report = GovernanceReport(
        run_id="r1",
        head_sha="abc",
        runner_version="1",
        checks={"demo": res},
        verdict=Verdict.PASS,
        pending_reasons=[],
        exit_code=0,
        warn_findings=0,
    )
    d = report.to_dict()
    assert d["run_id"] == "r1"
    assert d["verdict"] == "PASS"
    assert d["checks"]["demo"]["verdict"] == "PASS"


def test_error_hierarchy() -> None:
    with pytest.raises(RuntimeError):
        raise RunnerError("boom")
