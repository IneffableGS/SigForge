from __future__ import annotations

import tomllib

import yaml

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    Finding,
    MissingInputError,
    Severity,
    Verdict,
)


class CoverageEnforcementCheck:
    check_id = "coverage_enforcement"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        pyproject = ctx.root / cfg.inputs["pyproject_path"]
        ci = ctx.root / cfg.inputs["ci_workflow_path"]
        if not pyproject.is_file():
            raise MissingInputError(f"pyproject missing: {pyproject}")
        if not ci.is_file():
            raise MissingInputError(f"ci workflow missing: {ci}")
        expected = int(cfg.coverage["fail_under"])
        findings: list[Finding] = []
        with pyproject.open("rb") as fh:
            data = tomllib.load(fh)
        actual = (
            data.get("tool", {})
            .get("coverage", {})
            .get("report", {})
            .get("fail_under")
        )
        if actual is None or int(actual) != expected:
            findings.append(
                Finding(
                    "pyproject coverage fail_under mismatch",
                    {"expected": expected, "actual": actual},
                )
            )
        workflow = yaml.safe_load(ci.read_text(encoding="utf-8")) or {}
        runs: list[str] = []
        for job in workflow.get("jobs", {}).values():
            for step in job.get("steps", []):
                run = step.get("run")
                if isinstance(run, str):
                    runs.append(run)
        if not any(f"--cov-fail-under={expected}" in r for r in runs):
            findings.append(
                Finding(
                    "ci test job missing --cov-fail-under",
                    {"expected_flag": f"--cov-fail-under={expected}"},
                )
            )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={"fail_under": actual, "ci_flag_present": not findings},
        )
