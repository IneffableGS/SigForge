from __future__ import annotations

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


def under_frozen(path: str, frozen_paths: tuple[str, ...]) -> str | None:
    norm = path.replace("\\", "/")
    for fp in frozen_paths:
        f = fp.replace("\\", "/")
        if norm == f or norm.startswith(f.rstrip("/") + "/"):
            return fp
    return None


class FrozenZoneIntegrityCheck:
    check_id = "frozen_zone_integrity"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        exceptions = [e for e in cfg.exceptions if e.check_id == self.check_id]

        def covered(rel: str) -> bool:
            return any(rel in e.paths for e in exceptions)

        violations = 0
        warn_ignored = 0
        for m in ctx.mutations:
            if m.kind == "ignored":
                continue
            hit = under_frozen(m.path, cfg.frozen_paths) or (
                m.old_path is not None and under_frozen(m.old_path, cfg.frozen_paths)
            )
            if not hit:
                continue
            if covered(m.path):
                continue
            violations += 1
            findings.append(
                Finding(
                    f"frozen path mutation: {m.kind} {m.path} (frozen: {hit})",
                    {
                        "kind": m.kind,
                        "path": m.path,
                        "old_path": m.old_path,
                        "xy": m.xy,
                    },
                )
            )

        for fp in cfg.frozen_paths:
            base = ctx.root / fp
            if not base.is_dir():
                continue
            for f in base.rglob("*"):
                if not f.is_file():
                    continue
                rel = f.relative_to(ctx.root).as_posix()
                if rel in ctx.tracked:
                    continue
                if ctx.is_ignored(rel):
                    warn_ignored += 1
                    findings.append(
                        Finding(f"ignored artifact under frozen path: {rel}")
                    )
                else:
                    violations += 1
                    findings.append(
                        Finding(
                            f"untracked non-ignored file under frozen path: {rel}"
                        )
                    )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if violations else Verdict.PASS,
            findings=findings,
            meta={"violations": violations, "warn_ignored": warn_ignored},
        )
