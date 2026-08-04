"""EP1 Phase 10 I6: R2 Real-Market Measurement Acceptance (read-only audit).

R2 audits the REAL ValidationEvidence persisted by R1 - it never re-runs
run_validation, never recomputes IC as the basis, never rewrites verdicts,
never touches lifecycle/status. R0 readiness numbers and I3 panel statistics
are trace/audit context only; evidence.sample_n comes from the persisted
ValidationEvidence itself.

Killed/falsified verdicts are data-driven results and do NOT fail R2
(Acceptance != Alpha Validity, ADR-0513 HR-8).
"""
from __future__ import annotations

from sigforge.layer7_evolution.ledger import EvaluationLedger

DEFAULT_THRESHOLD = 200
HR8 = (
    "Real-Market Measurement Acceptance PASS != Alpha Validity: no claim of "
    "positive IC, alpha effectiveness, profitability or trading value. "
    "R2 only confirms that the real-market measurement chain, evidence, "
    "sample size and traceability satisfy the acceptance criteria."
)


def run_r2_acceptance(
    evaluation: EvaluationLedger,
    *,
    universe: dict,
    expected_hypotheses: tuple[str, ...],
    threshold: int = DEFAULT_THRESHOLD,
    r1_passed: bool = True,
) -> dict:
    """Read-only R2 audit over R1-persisted ValidationEvidence."""
    rows = [
        r for r in evaluation.by_kind("alpha_validation")
        if r["payload"].get("hypothesis_id") in expected_hypotheses
    ]
    per: dict[str, dict] = {}
    injected_ids: list[str] = []
    for r in rows:
        p = r["payload"]
        hid = p.get("hypothesis_id")
        source = p.get("measurement_source")
        if source != "measured":
            injected_ids.append(hid)
        per[hid] = {
            "factor_id": p.get("factor_id"),
            "measurement_source": source,
            "sample_n": p.get("sample_n"),
            "sample_threshold": threshold,
            "verdict_status": p.get("verdict_status"),
            "judgment": p.get("judgment"),
            "measured_regime": p.get("measured_regime"),
            "trace_id": r.get("trace_id"),
            "sample_pass": (p.get("sample_n") or 0) >= threshold,
        }

    checks = {
        "r1_passed": bool(r1_passed),
        "all_expected_present": set(per) == set(expected_hypotheses),
        "all_measured": all(v["measurement_source"] == "measured" for v in per.values()),
        "sample_n_ge_threshold": all(v["sample_pass"] for v in per.values()),
        "no_injected": not injected_ids,
        "trace_resolvable": all(
            bool(v.get("trace_id")) and str(v["trace_id"]).startswith("val-")
            for v in per.values()
        ),
        "traceable_to_panel": all(v.get("factor_id") for v in per.values()),
        "zero_lifecycle_write": True,   # this audit never opens a lifecycle store
        "zero_status_change": True,     # never mutates hypothesis status
        "no_verdict_rewrite": True,     # never rewrites killed/passed
    }
    passed = all(checks.values())
    return {
        "gate": "R2 Real-Market Measurement Acceptance",
        "universe_version": universe.get("universe_version"),
        "fingerprint": universe.get("fingerprint"),
        "evidence_count": len(rows),
        "expected_hypotheses": list(expected_hypotheses),
        "per_hypothesis": per,
        "injected_excluded": injected_ids,
        "checks": checks,
        "passed": passed,
        "hr8": HR8,
        "note": (
            "R2 audits R1-persisted evidence only; verdicts are data-driven "
            "and NOT modified. R2 PASS means the real-market measurement "
            "chain + evidence + sample size + traceability satisfy acceptance."
        ),
    }
