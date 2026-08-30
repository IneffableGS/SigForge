from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    GovernanceReport,
    RunnerError,
    Severity,
    Verdict,
)


class Check(Protocol):
    check_id: str
    severity: Severity
    pending_allowed: bool

    def run(self, ctx: RepoContext, cfg: object) -> CheckResult: ...


REGISTRY: dict[str, Check] = {}


def register(check: Check) -> None:
    REGISTRY[check.check_id] = check


def make_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def run_all(
    ctx: RepoContext,
    cfg: object,
    *,
    check_ids: list[str] | None = None,
) -> GovernanceReport:
    ids = sorted(check_ids) if check_ids is not None else sorted(REGISTRY)
    unknown = [cid for cid in ids if cid not in REGISTRY]
    if unknown:
        raise RunnerError(f"unknown check ids: {unknown}")
    results: dict[str, CheckResult] = {}
    for cid in ids:
        check = REGISTRY[cid]
        results[cid] = check.run(ctx, cfg)
    for cid, res in results.items():
        if res.verdict is Verdict.PENDING and not REGISTRY[cid].pending_allowed:
            raise RunnerError(
                f"check {cid} returned PENDING but pending is not declared for it"
            )
        if res.verdict is Verdict.PENDING and not res.pending_reasons:
            raise RunnerError(f"check {cid} returned PENDING without pending_reasons")
    block_fail = any(
        res.severity is Severity.BLOCK and res.verdict is Verdict.FAIL
        for res in results.values()
    )
    any_pending = any(res.verdict is Verdict.PENDING for res in results.values())
    if block_fail:
        verdict = Verdict.FAIL
    elif any_pending:
        verdict = Verdict.PENDING
    else:
        verdict = Verdict.PASS
    pending_reasons = [
        reason for res in results.values() for reason in res.pending_reasons
    ]
    warn_findings = sum(
        len(res.findings) for res in results.values() if res.severity is Severity.WARN
    )
    return GovernanceReport(
        run_id=make_run_id(),
        head_sha=ctx.head_sha,
        runner_version="1",
        checks=results,
        verdict=verdict,
        pending_reasons=pending_reasons,
        exit_code=1 if verdict is Verdict.FAIL else 0,
        warn_findings=warn_findings,
    )
