from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"


class Severity(StrEnum):
    BLOCK = "BLOCK"
    WARN = "WARN"


class GovernanceError(RuntimeError):
    """Base class for governance runner/config failures."""


class RunnerError(GovernanceError):
    """Invalid check registration or verdict contract violation."""


class MissingInputError(GovernanceError):
    """A required input artifact is missing; fail-closed (exit 3)."""


@dataclass(frozen=True)
class Finding:
    message: str
    evidence: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"message": self.message, "evidence": self.evidence}


@dataclass
class CheckResult:
    check_id: str
    severity: Severity
    verdict: Verdict
    findings: list[Finding] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    pending_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity.value,
            "verdict": self.verdict.value,
            "findings": [f.to_dict() for f in self.findings],
            "meta": self.meta,
            "pending_reasons": list(self.pending_reasons),
        }


@dataclass
class GovernanceReport:
    run_id: str
    head_sha: str
    runner_version: str
    checks: dict[str, CheckResult]
    verdict: Verdict
    pending_reasons: list[str]
    exit_code: int
    warn_findings: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "head_sha": self.head_sha,
            "runner_version": self.runner_version,
            "checks": {cid: res.to_dict() for cid, res in sorted(self.checks.items())},
            "verdict": self.verdict.value,
            "pending_reasons": list(self.pending_reasons),
            "warn_findings": self.warn_findings,
            "exit_code": self.exit_code,
        }
