from __future__ import annotations

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Severity, Verdict
from sigforge.governance.scan import collect_import_edges, find_sccs


class TrendReportCheck:
    check_id = "trend_report"
    severity = Severity.WARN
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edges = collect_import_edges(src_root)
        files = list(src_root.rglob("*.py"))
        loc_by_pkg: dict[str, int] = {}
        for f in files:
            pkg = f.relative_to(src_root).as_posix().split("/")[0]
            loc_by_pkg[pkg] = loc_by_pkg.get(pkg, 0) + len(
                f.read_text(encoding="utf-8", errors="replace").splitlines()
            )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.PASS,
            findings=[],
            meta={
                "scc_count": len(find_sccs(edges)),
                "file_count": len(files),
                "loc_by_pkg": dict(
                    sorted(loc_by_pkg.items(), key=lambda kv: -kv[1])
                ),
            },
        )
