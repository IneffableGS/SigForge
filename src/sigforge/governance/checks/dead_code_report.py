from __future__ import annotations

import shutil
import subprocess

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


class DeadCodeReportCheck:
    check_id = "dead_code_report"
    severity = Severity.WARN
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        if shutil.which("vulture") is None:
            findings.append(
                Finding("vulture not installed; dead-code report skipped")
            )
            return CheckResult(
                check_id=self.check_id,
                severity=self.severity,
                verdict=Verdict.PASS,
                findings=findings,
                meta={"vulture_findings": None, "skipped": True},
            )
        proc = subprocess.run(
            [
                "vulture",
                "src",
                "tests",
                "freqtrade",
                "vulture_whitelist.py",
                "--min-confidence",
                "80",
            ],
            cwd=ctx.root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.PASS,
            findings=findings,
            meta={"vulture_findings": len(lines), "sample": lines[:20]},
        )
