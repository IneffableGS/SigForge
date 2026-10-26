"""A2 Exit Gate — full Research -> Validation -> Memory -> Allocation cycle run.

Runs a complete two-cycle A2 loop through the real code paths (M0-M5):

  Cycle 1: HypothesisRegistry -> IC scorecard -> ValidationSpec -> Gate verdict
           -> Lifecycle Ledger + EvaluationLedger evidence -> Alpha Memory.
  Cycle 2: human author drafts (extends a killed hypothesis / references a
           cycle-1 verdict) -> V1 contract validation -> approval (author of
           record in the Ledger) -> validation.
  Allocation: passed -> ResearchStrategyCandidate -> Bandit eligible pool.
  Exit: run_cycle_validation asserts exit standards A/B/C/D and writes
        data_dir/exit_report.json.

Usage:
    python scripts/a2_exit_gate.py [--data-dir data/a2_exit_gate]

Exit code 0 when all A2 exit standards pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

def _safe_reset_data_dir(data_dir: Path) -> Path:
    """Reset a gate data directory under a path guard (never outside repo).

    Rejects the repo root and any target resolved outside the repo root.
    """
    repo_root = Path(__file__).resolve().parents[1]
    target = data_dir.expanduser().resolve()
    root = repo_root.resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise RuntimeError(f"refusing to delete outside repo root: {target}")
    if target == root:
        raise RuntimeError(f"refusing to delete repo root: {target}")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    return data_dir

import numpy as np

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.governance import evaluate_hypothesis_gate
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.loop import run_research_loop
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    build_memory_view,
    death_ledger,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec
from sigforge.layer7_evolution.ledger import EvaluationLedger

RETURNS = list(
    np.concatenate(
        [np.linspace(-0.002, 0.006, 40), np.random.default_rng(1).normal(0.008, 0.003, 210)]
    )
)

# hypothesis_id -> (expected gate status, lifecycle reason, IC series params)
CYCLE1_CASES = {
    "H01": ("passed", "GATE_PASSED", (0.10, 0.008)),  # strong positive -> validated
    "H02": ("killed", "IC_BELOW_RANGE", (0.005, 0.003)),  # inside noise band -> falsified
    "H05": ("killed", "REGIME_MISMATCH", (0.05, 0.005)),  # wrong side for SHORT -> falsified
}


def _ics(seed: int, mean: float, std: float, n: int = 250) -> list[float]:
    return list(float(x) for x in np.random.default_rng(seed).normal(mean, std, n))


def validate(
    registry: HypothesisRegistry,
    evaluation: EvaluationLedger,
    hypothesis_id: str,
    *,
    ics: list[float],
    expected_status: str,
) -> dict:
    """Real validation path: scorecard -> spec -> gate -> evidence -> lifecycle."""
    hypothesis = registry.get(hypothesis_id)
    if hypothesis is None:
        raise RuntimeError(f"hypothesis {hypothesis_id} not registered")
    spec = ValidationSpec(
        hypothesis=hypothesis,
        source_spec=SourceSpec.for_factor(hypothesis.source),
        # The A2 exit gate was judged on per-period Sharpe / Calmar; this harness
        # reproduces it, so it pins that basis (HG-OI02-1026 changed the default).
        policy=ValidationPolicy(risk_metric_basis="per_period"),
    )
    card = build_scorecard(
        hypothesis_id=hypothesis_id, ics=ics, window_returns=RETURNS, is_oos="OOS"
    )
    verdict = evaluate_hypothesis_gate(card, spec)
    if verdict.status != expected_status:
        raise RuntimeError(
            f"{hypothesis_id}: expected gate {expected_status!r}, got {verdict.status!r} "
            f"(failed={verdict.failed_checks})"
        )
    evidence = ValidationEvidence.from_validation(
        hypothesis=hypothesis, card=card, verdict=verdict, spec=spec
    )
    record_validation_evidence(evaluation, evidence, trace_id=f"val-{hypothesis_id}")
    if verdict.status == "passed":
        registry.update_status(
            hypothesis_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
            evidence="validation started",
        )
        registry.update_status(
            hypothesis_id, "passed", reason_primary="GATE_PASSED",
            evidence="gate verdict=passed",
        )
    else:
        registry.update_status(
            hypothesis_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
            evidence="validation started",
        )
        registry.update_status(
            hypothesis_id, "killed", reason_primary=CYCLE1_CASES[hypothesis_id][1]
            if hypothesis_id in CYCLE1_CASES else "IC_BELOW_RANGE",
            evidence="gate verdict=killed",
        )
    return {
        "hypothesis_id": hypothesis_id,
        "gate_status": verdict.status,
        "judgment": verdict.judgment,
        "ic_mean": card.ic_mean,
        "normalized_ic_mean": evidence.normalized_ic_mean,
        "sample_n": card.sample_n,
    }


def _draft(
    *,
    source: str,
    description: str,
    provenance: tuple[str, ...],
    extends_prior: str | None = None,
) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=f"DR-{source}",
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=description,
        name=description,
        rationale="cycle-2 draft responding to cycle-1 memory",
        author_of_record="a2-exit-gate",
        symbol="BTC/USDT",
        provenance=provenance,
        extends_prior=extends_prior,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="A2 exit-gate full-cycle run")
    parser.add_argument("--data-dir", default="data/a2_exit_gate")
    args = parser.parse_args()
    data_dir = _safe_reset_data_dir(Path(args.data_dir))
    lifecycle_db = data_dir / "alpha_lifecycle.db"
    eval_db = data_dir / "sigforge_evaluation.db"

    lifecycle = LifecycleLedger(lifecycle_db)
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(eval_db)

    # ---- Cycle 1: validate builtins through the real gate path ----
    cycle1_results = []
    for hypothesis_id, (expected, _reason, (mean, std)) in CYCLE1_CASES.items():
        cycle1_results.append(
            validate(registry, evaluation, hypothesis_id, ics=_ics(hash(hypothesis_id) % 10000, mean, std), expected_status=expected)
        )

    memories = build_memory_view(registry, evaluation_ledger=evaluation)
    causes = death_ledger(memories)
    print(f"[cycle 1] validated={len(cycle1_results)} deaths={len(causes)}")
    for cause in causes:
        print(f"  killed {cause.hypothesis_id} {cause.source}/{cause.effective_regime} "
              f"reason={cause.reason_primary}")

    cycle_start = datetime.now(timezone.utc).isoformat()

    # ---- Cycle 2: human author drafts from cycle-1 Memory ----
    h06 = approve_draft(
        _draft(
            source="ob_imbalance",
            description="ob imbalance with volatility filter (extends killed H02)",
            provenance=("H02",),
            extends_prior="H02",
        ),
        registry,
        author_of_record="a2-exit-gate",
    )
    h07 = approve_draft(
        _draft(
            source="open_interest",
            description="open interest momentum informed by H01 funding verdict",
            provenance=("H01",),
        ),
        registry,
        author_of_record="a2-exit-gate",
    )
    assert (h06.hypothesis_id, h07.hypothesis_id) == ("H06", "H07"), (h06, h07)
    cycle2_results = [
        validate(registry, evaluation, "H06", ics=_ics(606, 0.09, 0.008), expected_status="passed"),
        validate(registry, evaluation, "H07", ics=_ics(707, 0.08, 0.007), expected_status="passed"),
    ]
    print(f"[cycle 2] approved={h06.hypothesis_id},{h07.hypothesis_id} validated=2")

    # ---- Allocation: passed -> candidate -> eligible pool ----
    _, candidates, pool = run_research_loop(registry, evaluation_ledger=evaluation)
    print(f"[allocation] candidates={len(candidates)} eligible_pool={pool.count}")

    # ---- Exit assertions A/B/C/D ----
    from sigforge.layer7_evolution.alpha.cycle import run_cycle_validation

    report = run_cycle_validation(
        registry, evaluation_ledger=evaluation, cycle_start=cycle_start
    )
    lifecycle.close()

    exit_report = {
        "data_dir": str(data_dir),
        "cycle_start": cycle_start,
        "report": report.to_dict(),
        "cycle1_validation": cycle1_results,
        "cycle2_validation": cycle2_results,
        "eligible_pool": [c.to_dict() for c in pool.candidates],
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(exit_report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print()
    print(f"cycle 1 digest: passed={report.cycle1['passed']} killed={report.cycle1['killed']} "
          f"backlog={report.cycle1['backlog']}")
    print(f"cycle 2 digest: passed={report.cycle2['passed']} killed={report.cycle2['killed']} "
          f"backlog={report.cycle2['backlog']}")
    for check in report.checks:
        print(f"  {check.name}: {'OK' if check.ok else 'FAIL'}"
              + (f"  violations={list(check.violations)}" if check.violations else ""))
    print(f"\nA2 EXIT GATE: {'PASS' if report.passed else 'FAIL'}")
    print(f"report: {data_dir / 'exit_report.json'}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
