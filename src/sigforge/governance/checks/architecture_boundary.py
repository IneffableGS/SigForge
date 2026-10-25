from __future__ import annotations

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict
from sigforge.governance.scan import PLANE, collect_import_edges, find_sccs


_RESEARCH_PREDICTION = {
    "layer2_forecast",
    "layer2_factor",
    "layer3_research",
    "layer3_scenario",
}


def _is_violation(src: str, dst: str) -> bool:
    if PLANE.get(src) == "Cognition" and dst == "layer5_execution":
        return True
    if src in _RESEARCH_PREDICTION and dst == "layer5_execution":
        return True
    if src == "cli" and dst == "layer5_execution":
        return True
    if src == "contracts" and dst.startswith("layer"):
        return True
    return False


class ArchitectureBoundaryCheck:
    check_id = "architecture_boundary"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edges = collect_import_edges(src_root)
        violations = sorted(
            (s, d) for s, dsts in edges.items() for d in dsts if _is_violation(s, d)
        )
        baseline = cfg.architecture_baseline
        baseline_set = {(e.src, e.dst) for e in baseline.edges}
        new_violations = [v for v in violations if v not in baseline_set]
        baseline_warn = [v for v in violations if v in baseline_set]
        stale_baseline = sorted(baseline_set - set(violations))
        findings: list[Finding] = []
        for src, dst in new_violations:
            findings.append(
                Finding(
                    f"new architecture violation: {src} -> {dst}",
                    {"src": src, "dst": dst},
                )
            )
        for src, dst in baseline_warn:
            findings.append(Finding(f"baseline debt (warn): {src} -> {dst}"))
        for src, dst in stale_baseline:
            findings.append(Finding(f"stale baseline entry (warn): {src} -> {dst}"))
        sccs = find_sccs(edges)
        largest = max((len(scc) for scc in sccs), default=0)
        ceiling = cfg.import_cycle_ceiling
        cycle_grew = ceiling is not None and largest > ceiling.max_largest_scc_size
        if ceiling is not None:
            if cycle_grew:
                findings.append(
                    Finding(
                        f"import cycle grew: largest SCC {largest} packages > approved "
                        f"ceiling {ceiling.max_largest_scc_size} ({ceiling.approved_id})",
                        {"largest_scc_size": largest, "ceiling": ceiling.max_largest_scc_size},
                    )
                )
            elif largest < ceiling.max_largest_scc_size:
                findings.append(
                    Finding(
                        f"import cycle shrank to {largest} packages (warn): lower "
                        f"import_cycle_ceiling.max_largest_scc_size to {largest}"
                    )
                )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if new_violations or cycle_grew else Verdict.PASS,
            findings=findings,
            meta={
                "new_violations": new_violations,
                "baseline_warn": baseline_warn,
                "stale_baseline": stale_baseline,
                "scc_count": len(sccs),
                # Packages caught in the largest import cycle; may only shrink below
                # the Human Gate approved import_cycle_ceiling (HG-AUDIT-1025-07).
                "largest_scc_size": largest,
                "import_cycle_ceiling": ceiling.max_largest_scc_size if ceiling else None,
                "sccs": sccs,
            },
        )
