from __future__ import annotations

import json
from pathlib import Path

from sigforge.governance.evidence import write_evidence
from sigforge.governance.model import CheckResult, GovernanceReport, Severity, Verdict


def _report() -> GovernanceReport:
    res = CheckResult("demo", Severity.BLOCK, Verdict.PASS, meta={"n": 1})
    return GovernanceReport(
        run_id="20260830T000000Z",
        head_sha="abc123",
        runner_version="1",
        checks={"demo": res},
        verdict=Verdict.PASS,
        pending_reasons=[],
        exit_code=0,
    )


def test_writes_summary_and_per_check(tmp_path: Path) -> None:
    out = tmp_path / "ev"
    summary = write_evidence(_report(), out)
    assert summary.name == "summary.json"
    assert (out / "demo.json").is_file()
    data = json.loads(summary.read_text(encoding="utf-8"))
    assert data["verdict"] == "PASS"
    assert data["checks"]["demo"]["meta"] == {"n": 1}


def test_deterministic_bytes(tmp_path: Path) -> None:
    out1 = tmp_path / "a"
    out2 = tmp_path / "b"
    write_evidence(_report(), out1)
    write_evidence(_report(), out2)
    assert (out1 / "summary.json").read_bytes() == (out2 / "summary.json").read_bytes()
