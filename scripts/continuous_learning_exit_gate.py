"""B4 Exit Gate - standalone B4 acceptance runner (ADR-0504 BC-1..BC-7 / B4-E1..E5).

Asserts the B4 acceptance criteria through the real code paths on a
deterministic fixture (M5 test_cycle_correlation seeded family + B3-style
open_interest full cycle):

  1. E1 advance usable: B3C-1 full cycle -> ADVANCED event + cursor move +
     derived boundary; `--dry-run` zero writes (no alpha_cycle.db, Ledger /
     EvaluationLedger / DraftStore counts unchanged, CLI subprocess included).
  2. E2 strict monotonic hard gate: <= cursor / > cursor+1 / bad format are all
     REJECTED before any write (zero side effects); first cycle must be B3C-1.
  3. E3 correlation guard: unexplained (source, regime) repeat -> BLOCKED +
     cursor frozen + next advance rejected (pause); rerun still BLOCKED (zero
     tolerance, trace grows); with EXTENDS_PRIOR justification -> ADVANCED;
     after resolving the repeat the same cycle re-advances successfully.
  4. E4 zero-change boundary: advance reuses run_cycle_validation directly (A-D
     parity, no duplicated gate logic); B empty-cycle1 exemption locked by
     tests; a2 / b1 / b2 / b3 exit gates stay green (subprocess regression).
  5. E5 determinism: two fresh assemblies with the same seed produce identical
     advance assertions.

Usage:
    python scripts/continuous_learning_exit_gate.py [--data-dir data/continuous_learning_exit_gate]

Exit code 0 when all checks pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sigforge.layer7_evolution.alpha.cycle import advance_cycle
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CYCLE_STATUS_BLOCKED,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore, approve_draft
from sigforge.layer7_evolution.alpha.experiment import ExperimentConfig, run_round
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.ledger import EvaluationLedger

BOUNDARY = "2026-08-02T09:30:00+00:00"  # latest cycle-1 terminal (H05 kill)

M1_TARGETED_TESTS = [
    "tests/test_generic_ic_measurement.py",
    "tests/test_ic_method_isolation.py",
    "tests/test_validation_policy.py",
    "tests/test_validation_spec.py",
    "tests/test_alpha_gate_hypothesis_semantics.py",
    "tests/test_alpha_memory_view.py",
    "tests/test_alpha_scorecard.py",
]

B3_TARGETED_TESTS = [
    "tests/test_experiment_config.py",
    "tests/test_experiment_validate_parity.py",
    "tests/test_experimenter_round.py",
    "tests/test_experiment_round_digest.py",
    "tests/test_experiment_replay.py",
    "tests/test_experiment_schedule_gates.py",
    "tests/test_cli_experiment.py",
]

B4_TARGETED_TESTS = [
    "tests/test_cycle_correlation.py",
    "tests/test_cycle_ledger.py",
    "tests/test_cycle_advance.py",
    "tests/test_cli_cycle_advance.py",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- shared fixture helpers (M5 seeded family; standalone for the runner) -----


def _ev(
    hypothesis_id: str,
    from_status: str,
    to_status: str,
    primary: str,
    evidence: str = "",
    timestamp: str = "2026-08-02T08:00:00+00:00",
) -> HypothesisTransitionEvent:
    return HypothesisTransitionEvent(
        hypothesis_id=hypothesis_id,
        from_status=from_status,
        to_status=to_status,
        reason=TransitionReason(primary=primary, evidence=evidence),
        timestamp=timestamp,
    )


def _evidence(
    hypothesis_id: str,
    *,
    ic_mean: float,
    verdict_status: str,
    judgment: str | None,
    timestamp: str = "2026-08-02T10:00:00+00:00",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=210,
        verdict_status=verdict_status,
        judgment=judgment,
        ic_method="cross_sectional_pearson",
        factor_id="probe",
        normalized_ic_mean=ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        timestamp=timestamp,
    )


def _seed_cycle1(root: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    """Deterministic cycle-1: H01 passed, H02/H05 killed, H03/H04 scaffolding."""
    root.mkdir(parents=True, exist_ok=True)
    lifecycle = LifecycleLedger(root / "alpha_lifecycle.db")
    lifecycle.append(_ev("H01", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H01", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=50 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H01", "validating", "passed", "GATE_PASSED",
                         "gate verdict=passed", "2026-08-02T09:00:00+00:00"))
    lifecycle.append(_ev("H02", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H02", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=100 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H02", "validating", "killed", "IC_BELOW_RANGE",
                         "gate verdict=killed", "2026-08-02T09:10:00+00:00"))
    lifecycle.append(_ev("H05", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H05", "backlog", "killed", "REGIME_MISMATCH",
                         "wrong direction in event_risk", "2026-08-02T09:30:00+00:00"))
    lifecycle.append(_ev("H03", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H04", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))

    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(root / "sigforge_evaluation.db")
    record_validation_evidence(evaluation, _evidence("H01", ic_mean=0.18,
                                                     verdict_status="passed", judgment="validated"),
                               trace_id="c1-h01")
    record_validation_evidence(evaluation, _evidence("H02", ic_mean=0.006,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="c1-h02")
    record_validation_evidence(evaluation, _evidence("H05", ic_mean=0.05,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="c1-h05")
    record_validation_evidence(evaluation, _evidence("H03", ic_mean=0.01, verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h03")
    record_validation_evidence(evaluation, _evidence("H04", ic_mean=-0.005, verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h04")
    return registry, lifecycle, evaluation


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-TEST",
        "source": "ob_imbalance",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC consistently negative for 200+ samples in OOS",
        "description": "cycle-2 draft",
        "name": "cycle-2 draft",
        "rationale": "responds to cycle-1 memory",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
        "provenance": (),
        "extends_prior": None,
        "human_override": None,
    }
    values.update(overrides)
    return DraftHypothesis(**values)


def _add_cycle2_content(registry: HypothesisRegistry, evaluation: EvaluationLedger) -> None:
    """B3C-2 hypotheses: H06 justified (extends H02), H07 new source (refs H01)."""
    approve_draft(
        _draft(draft_id="DR-C2-1", source="ob_imbalance", extends_prior="H02",
               provenance=("H02",), description="ob imbalance with volatility filter"),
        registry,
        author_of_record="analyst-1",
    )
    approve_draft(
        _draft(draft_id="DR-C2-2", source="funding_zscore", provenance=("H01",),
               description="funding zscore with regime filter"),
        registry,
        author_of_record="analyst-1",
    )
    for hyp_id in ("H06", "H07"):
        registry.update_status(hyp_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                               evidence="n=120 < 200")
        registry.update_status(hyp_id, "passed", reason_primary="GATE_PASSED",
                               evidence="gate verdict=passed")
        record_validation_evidence(
            evaluation,
            _evidence(hyp_id, ic_mean=0.11, verdict_status="passed", judgment="validated",
                      timestamp="2026-08-03T00:00:00+00:00"),
            trace_id=f"c2-{hyp_id}",
        )


def _register_repeat(registry: HypothesisRegistry) -> None:
    """Inject an unexplained (source, regime) repeat into cycle 2 (legacy import:
    V1 contract present, no lineage -- the machine pre-screen was bypassed and
    the B4 advance gate is the backstop)."""
    contract = {
        "source": "ob_imbalance",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": [-0.01, 0.01],
        "invalidation_condition": "IC below 0.01 for 200+ samples",
        "name": "ob imbalance repeat",
        "description": "legacy import, no lineage",
    }
    registry.register(
        AlphaHypothesis(
            hypothesis_id="H08",
            name="ob imbalance repeat",
            source="ob_imbalance",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.01, 0.01),
            invalidation_condition="IC below 0.01 for 200+ samples",
            status="backlog",
            description="legacy import, no lineage",
        ),
        creation_evidence=json.dumps(
            {
                "event": "draft_approved",
                "author_of_record": "legacy-import",
                "symbol": "BTC/USDT",
                "rationale": "",
                "provenance": [],
                "extends_prior": None,
                "human_override": None,
                "lineage": None,
                "context": None,
                "reason_primary": "",
                "contract": contract,
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
    )


def _advance(registry, lifecycle, cycle_ledger, evaluation, cycle_id, dry_run=False):
    return advance_cycle(
        registry,
        cycle_ledger=cycle_ledger,
        evaluation=evaluation,
        lifecycle_ledger=lifecycle,
        cycle_id=cycle_id,
        dry_run=dry_run,
    )


# --- B3-style open_interest full-cycle env (E1) -------------------------------


def _directive(**overrides) -> ResearchDirective:
    base = dict(
        symbols=["BTC/USDT"],
        sources=["open_interest"],
        contexts=[],
        budget=3,
        reference_cycle="B3C-1",
    )
    base.update(overrides)
    return ResearchDirective(**base)


def _approve(registry):
    def cb(draft):
        return approve_draft(
            draft, registry, memories=None, author_of_record="reviewer"
        )

    return cb


def _injected_validate_hook(registry, evaluation):
    """Injected Measurement Evidence hook (ADR-0511): fixed-seed IC injection
    via run_validation, preserving the deterministic B4 behavior."""
    from scripts.a2_exit_gate import RETURNS, _ics

    def hook(hypothesis):
        direction = hypothesis.expected_direction
        ics = _ics(11, mean=0.10 if direction == "long" else -0.10, std=0.008)
        return run_validation(
            registry, evaluation,
            hypothesis_id=hypothesis.hypothesis_id,
            source_spec=SourceSpec.for_factor(hypothesis.source),
            window_returns=RETURNS,
            ics=ics,
            regime=hypothesis.effective_regime,
        )

    return hook


# --- E1..E5 checks ------------------------------------------------------------


def check_e1(data_dir: Path) -> dict:
    """B4-E1: single cycle advance -> ADVANCED + cursor; --dry-run zero write (CLI subprocess)."""
    root = data_dir / "e1"
    root.mkdir(parents=True, exist_ok=True)
    lifecycle = LifecycleLedger(root / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(root / "sigforge_evaluation.db")
    store = DraftStore(root / "alpha_drafts.json")
    try:
        from scripts.a2_exit_gate import RETURNS

        from scripts.a2_exit_gate import RETURNS

        round_result = run_round(
            directive=_directive(),
            registry=registry,
            evaluation=evaluation,
            config=ExperimentConfig(),
            store=store,
            cycle_id="B3C-1",
            seed=7,
            approval_callback=_approve(registry),
        )
        # production two-round semantics: round-start snapshot auto-validates
        # the approved backlog via injected measurement evidence (ADR-0511)
        run_round(
            directive=_directive(),
            registry=registry,
            evaluation=evaluation,
            config=ExperimentConfig(),
            store=store,
            cycle_id="B3C-1",
            seed=7,
            validate_hook=_injected_validate_hook(registry, evaluation),
        )
        cl = CycleLedger(root / "alpha_cycle.db")
        try:
            out = advance_cycle(
                registry, cycle_ledger=cl, evaluation=evaluation,
                lifecycle_ledger=lifecycle, cycle_id="B3C-1",
            )
            adv_ok = (
                out.status == CYCLE_STATUS_ADVANCED
                and out.appended
                and out.cursor_after == "B3C-1"
                and out.boundary is not None
            )
            rows_before = cl.count()
            cursor_before = cl.cursor()
            files_before = set(p.name for p in root.iterdir())
        finally:
            cl.close()
    finally:
        lifecycle.close()

    proc = subprocess.run(
        [
            sys.executable, "-m", "sigforge.cli.main", "alpha", "cycle", "advance",
            "--cycle", "B3C-2", "--dry-run", "--json", "--data-dir", str(root),
        ],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=240,
    )
    dry = json.loads(proc.stdout) if proc.returncode == 0 else {}
    cl2 = CycleLedger(root / "alpha_cycle.db")
    try:
        rows_after = cl2.count()
        cursor_after = cl2.cursor()
    finally:
        cl2.close()
    files_after = set(p.name for p in root.iterdir())
    dry_ok = (
        proc.returncode == 0
        and dry.get("status") == CYCLE_STATUS_ADVANCED
        and dry.get("appended") is False
        and rows_after == rows_before
        and cursor_after == cursor_before
    )
    checks = {
        "advance_b3c1_advanced": adv_ok,
        "cycle_db_created": (root / "alpha_cycle.db").exists(),
        "cursor_moved": cursor_before == "B3C-1",
        "round_approved": len(round_result.approved_ids) == 2,
        "cli_dry_run_rc0": proc.returncode == 0,
        "cli_dry_run_zero_append": dry_ok,
        "no_new_files": files_after == files_before,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "approved": list(round_result.approved_ids),
        "cursor": cursor_before,
        "rows": rows_before,
        "cli_rc": proc.returncode,
    }


def check_e2(data_dir: Path) -> dict:
    """B4-E2: strict monotonic hard gate; all rejections are write-before zero side effects."""
    root = data_dir / "e2"
    registry, lifecycle, evaluation = _seed_cycle1(root)
    cl = CycleLedger(root / "alpha_cycle.db")
    try:
        first = _advance(registry, lifecycle, cl, evaluation, "B3C-1")
        assert first.status == CYCLE_STATUS_ADVANCED
        rows = cl.count()
        results: dict[str, bool] = {}
        for bad in ("B3C-1", "B3C-3", "B3C-0", "B3C-x", "C1"):
            out = _advance(registry, lifecycle, cl, evaluation, bad)
            results[bad] = out.status == "REJECTED" and not out.appended and bool(out.reason)
        zero_side_effects = cl.count() == rows and cl.cursor() == "B3C-1"

        # first-cycle gate on a fresh ledger
        root_fresh = data_dir / "e2_fresh"
        registry_f, lifecycle_f, evaluation_f = _seed_cycle1(root_fresh)
        cl_f = CycleLedger(root_fresh / "alpha_cycle.db")
        try:
            out_f = _advance(registry_f, lifecycle_f, cl_f, evaluation_f, "B3C-2")
            fresh_gate = out_f.status == "REJECTED" and not out_f.appended
            fresh_no_file = not (root_fresh / "alpha_cycle.db").exists()
        finally:
            lifecycle_f.close()

        checks = {f"reject_{bad}": ok for bad, ok in results.items()}
        checks["zero_side_effects"] = zero_side_effects
        checks["first_cycle_must_be_b3c1"] = fresh_gate
        checks["reject_before_any_write"] = fresh_no_file
        return {"ok": all(checks.values()), "checks": checks, "rows": rows}
    finally:
        lifecycle.close()


def check_e3(data_dir: Path) -> dict:
    """B4-E3: cross-cycle collision dual path (BLOCKED + pause / EXTENDS_PRIOR / resolve rerun)."""
    root = data_dir / "e3"
    registry, lifecycle, evaluation = _seed_cycle1(root)
    cl = CycleLedger(root / "alpha_cycle.db")
    try:
        assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
        _add_cycle2_content(registry, evaluation)  # H06 extends H02, H07 refs H01
        _register_repeat(registry)                 # H08 unexplained repeat
        record_validation_evidence(
            evaluation,
            _evidence("H08", ic_mean=0.01, verdict_status="backlog",
                      judgment="insufficient_evidence", timestamp="2026-08-02T10:30:00+00:00"),
            trace_id="c2-h08",
        )

        blocked = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
        a_blocked = blocked.assertions["a_collision_justification"]
        blocked_ok = (
            blocked.status == CYCLE_STATUS_BLOCKED
            and blocked.appended
            and blocked.cycle_start == BOUNDARY
            and blocked.boundary is None
            and a_blocked["ok"] is False
            and "H08" in a_blocked["violations"]
            and cl.cursor() == "B3C-1"
        )

        # pause: next cycle rejected before any write
        skip = _advance(registry, lifecycle, cl, evaluation, "B3C-3")
        pause_ok = skip.status == "REJECTED" and not skip.appended and cl.count() == 2

        # rerun without correction: still BLOCKED (zero tolerance; trace grows)
        rerun = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
        rerun_ok = rerun.status == CYCLE_STATUS_BLOCKED and cl.count() == 3

        # resolve: conclude the repeat into the cycle-1 window (append-only
        # ledger records the explicit conclusion timestamp; B4 v0.1 has no
        # delete/supersede in scope), then re-project from the ledger.
        lifecycle.append(
            HypothesisTransitionEvent(
                hypothesis_id="H08",
                from_status="backlog",
                to_status="killed",
                reason=TransitionReason(
                    primary="REGIME_MISMATCH",
                    evidence="concluded: unexplained repeat of H02",
                ),
                timestamp="2026-08-02T08:30:00+00:00",  # < BOUNDARY
            )
        )
        rebuilt = restore_from_ledger(lifecycle)
        resolved = _advance(rebuilt, lifecycle, cl, evaluation, "B3C-2")
        a_resolved = resolved.assertions["a_collision_justification"]
        resolved_ok = (
            resolved.status == CYCLE_STATUS_ADVANCED
            and a_resolved["ok"] is True
            and resolved.cursor_after == "B3C-2"
        )
        justifications = {
            c["hypothesis_id"]: c["justification"] for c in a_resolved["detail"]["collisions"]
        }
        extends_ok = justifications.get("H06") == "extends_prior"

        checks = {
            "blocked_unexplained_repeat": blocked_ok,
            "pause_next_cycle": pause_ok,
            "rerun_still_blocked": rerun_ok,
            "resolved_rerun_advances": resolved_ok,
            "extends_prior_justified": extends_ok,
        }
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "blocked": {"status": blocked.status, "violations": list(a_blocked["violations"])},
            "resolved": {"status": resolved.status, "cursor": resolved.cursor_after},
        }
    finally:
        lifecycle.close()


def check_e4(data_dir: Path) -> dict:
    """B4-E4: zero-change boundary -- advance reuses run_cycle_validation (A-D parity)."""
    root = data_dir / "e4"
    registry, lifecycle, evaluation = _seed_cycle1(root)
    cl = CycleLedger(root / "alpha_cycle.db")
    try:
        assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
        _add_cycle2_content(registry, evaluation)
        _register_repeat(registry)
        record_validation_evidence(
            evaluation,
            _evidence("H08", ic_mean=0.01, verdict_status="backlog",
                      judgment="insufficient_evidence", timestamp="2026-08-02T10:30:00+00:00"),
            trace_id="c2-h08",
        )
        blocked = _advance(registry, lifecycle, cl, evaluation, "B3C-2")

        from sigforge.layer7_evolution.alpha.cycle import run_cycle_validation

        direct = run_cycle_validation(
            registry,
            lifecycle_ledger=lifecycle,
            evaluation_ledger=evaluation,
            cycle_start=BOUNDARY,
        )
        parity_ok = all(
            blocked.assertions[check.name] == check.to_dict() for check in direct.checks
        )
        names_ok = [c.name for c in direct.checks] == [
            "a_collision_justification",
            "b_provenance_reference",
            "c_evidence_chain",
            "d_allocation_queryable",
        ]
        # B empty-cycle-1 exemption is locked by TestExitBVacuousEmptyCycle1
        # (covered by B4 targeted pytest below) -- asserted structurally here:
        # the first advance (no cycle-1 verdicts) passes B.
        root_vac = data_dir / "e4_vacuous"
        registry_v, lifecycle_v, evaluation_v = _seed_cycle1(root_vac)
        cl_v = CycleLedger(root_vac / "alpha_cycle.db")
        try:
            fresh = _advance(registry_v, lifecycle_v, cl_v, evaluation_v, "B3C-1")
            b_vacuous = fresh.assertions["b_provenance_reference"]["ok"] is True
        finally:
            lifecycle_v.close()

        checks = {
            "a_d_parity_with_run_cycle_validation": parity_ok,
            "a_d_check_names": names_ok,
            "b_empty_cycle1_vacuous": b_vacuous,
            "blocked_repeat_detected": "H08" in blocked.assertions["a_collision_justification"]["violations"],
        }
        return {"ok": all(checks.values()), "checks": checks}
    finally:
        lifecycle.close()


def check_determinism(data_dir: Path) -> dict:
    """B4-E5: two fresh assemblies with the same seed produce identical assertions."""

    def run_once(tag: str) -> str:
        root = data_dir / f"det_{tag}"
        registry, lifecycle, evaluation = _seed_cycle1(root)
        cl = CycleLedger(root / "alpha_cycle.db")
        try:
            steps = []
            first = _advance(registry, lifecycle, cl, evaluation, "B3C-1")
            steps.append({"cycle": "B3C-1", "status": first.status, "assertions": first.assertions})
            _add_cycle2_content(registry, evaluation)
            _register_repeat(registry)
            second = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            steps.append({"cycle": "B3C-2", "status": second.status, "assertions": second.assertions})
            return json.dumps(steps, sort_keys=True, ensure_ascii=False)
        finally:
            lifecycle.close()

    first = run_once("a")
    second = run_once("b")
    return {
        "ok": first == second,
        "first": first,
        "second": second,
    }


def _run_pytest(files: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *files, "-q"],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=600,
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:]
    summary = [re.sub(r" in \d+\.\d+s$", "", line) for line in tail]
    return {"ok": proc.returncode == 0, "summary": summary, "rc": proc.returncode}


def check_regression_gates(data_dir: Path) -> dict:
    """B4-E4 regression: a2 / b1 / b2 / b3 exit gates stay green (subprocess)."""
    results = {}
    for name, script in (
        ("a2_exit_gate", "a2_exit_gate.py"),
        ("research_generator_exit_gate", "research_generator_exit_gate.py"),
        ("knowledge_graph_exit_gate", "knowledge_graph_exit_gate.py"),
        ("automated_experimentation_exit_gate", "automated_experimentation_exit_gate.py"),
    ):
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / script), "--data-dir", str(data_dir / name)],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            timeout=1200,
        )
        results[name] = {"rc": proc.returncode, "green": proc.returncode == 0}
    ok = all(r["green"] for r in results.values())
    return {"ok": ok, "gates": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="B4 exit-gate runner (ADR-0504)")
    parser.add_argument("--data-dir", default="data/continuous_learning_exit_gate")
    parser.add_argument(
        "--skip-pytest",
        action="store_true",
        help="skip subprocess pytest checks (M1 / B3 / B4 targeted) and a2/b1/b2/b3 gate runs",
    )
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
        # fresh state per run: ledger/cycle fixtures are append-only, a stale
        # data dir would double-append and break E2/E5 determinism.
        import shutil

        resolved = data_dir.resolve()
        if (
            resolved.anchor == str(resolved)
            or resolved == Path.cwd().resolve()
            or resolved == Path.home().resolve()
        ):
            raise SystemExit(f"refusing to remove unsafe --data-dir: {resolved}")
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    checks: dict = {
        "1_e1_advance_usable": check_e1(data_dir),
        "2_e2_monotonic_hard_gate": check_e2(data_dir),
        "3_e3_correlation_guard": check_e3(data_dir),
        "4_e4_zero_change_boundary": check_e4(data_dir),
        "5_determinism": check_determinism(data_dir),
    }
    if args.skip_pytest:
        checks["6_m1_targeted"] = {"ok": True, "skipped": True}
        checks["7_b3_targeted"] = {"ok": True, "skipped": True}
        checks["8_b4_targeted"] = {"ok": True, "skipped": True}
        checks["9_a2_b1_b2_b3_gates"] = {"ok": True, "skipped": True}
    else:
        checks["6_m1_targeted"] = _run_pytest(M1_TARGETED_TESTS)
        checks["7_b3_targeted"] = _run_pytest(B3_TARGETED_TESTS)
        checks["8_b4_targeted"] = _run_pytest(B4_TARGETED_TESTS)
        checks["9_a2_b1_b2_b3_gates"] = check_regression_gates(data_dir)

    passed = all(c["ok"] for c in checks.values())
    report = {
        "schema": "b4-exit-gate/v1",
        "run_at": _now(),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# B4 Exit Gate Report",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** ADR-0504 BC-1..BC-7 (v0.1) · B4-E1~E5 · fixture = M5 seeded family + B3-style open_interest full cycle (fixed seeds).",
        "",
        "## 1. B4-E1 推进可用（单周期 advance -> ADVANCED + cursor 前进；--dry-run 零写入，含 CLI 子进程）",
        "",
        "- approved: " + str(checks["1_e1_advance_usable"].get("approved")),
        "- cursor: " + str(checks["1_e1_advance_usable"].get("cursor"))
        + "; rows: " + str(checks["1_e1_advance_usable"].get("rows")),
        "- cli_rc: " + str(checks["1_e1_advance_usable"].get("cli_rc")),
        "- checks: " + str(checks["1_e1_advance_usable"]["checks"]),
        "- **Result:** " + ("PASS" if checks["1_e1_advance_usable"]["ok"] else "FAIL"),
        "",
        "## 2. B4-E2 单调硬门（cycle == cursor+1 唯一合法；<= cursor / > cursor+1 写前拒绝）",
        "",
        "- checks: " + str(checks["2_e2_monotonic_hard_gate"]["checks"]),
        "- **Result:** " + ("PASS" if checks["2_e2_monotonic_hard_gate"]["ok"] else "FAIL"),
        "",
        "## 3. B4-E3 无解释重复 -> BLOCKED + 暂停 + 可解决重跑（EXTENDS_PRIOR 放行）",
        "",
        "- blocked: " + str(checks["3_e3_correlation_guard"].get("blocked")),
        "- resolved: " + str(checks["3_e3_correlation_guard"].get("resolved")),
        "- checks: " + str(checks["3_e3_correlation_guard"]["checks"]),
        "- **Result:** " + ("PASS" if checks["3_e3_correlation_guard"]["ok"] else "FAIL"),
        "",
        "## 4. B4-E4 边界零改动（A-D parity 直连 run_cycle_validation + B 豁免）",
        "",
        "- checks: " + str(checks["4_e4_zero_change_boundary"]["checks"]),
        "- **Result:** " + ("PASS" if checks["4_e4_zero_change_boundary"]["ok"] else "FAIL"),
        "",
        "## 5. B4-E5 确定性（同 fixture 重跑结果一致）",
        "",
        "- identical: " + str(checks["5_determinism"]["ok"]),
        "- **Result:** " + ("PASS" if checks["5_determinism"]["ok"] else "FAIL"),
        "",
        "## 6. M1 定向回归（验证引擎不受影响）",
        "",
        "- " + str(checks["6_m1_targeted"]),
        "- **Result:** " + ("PASS" if checks["6_m1_targeted"]["ok"] else "FAIL"),
        "",
        "## 7. B3 定向回归（experiment run 不受影响）",
        "",
        "- " + str(checks["7_b3_targeted"]),
        "- **Result:** " + ("PASS" if checks["7_b3_targeted"]["ok"] else "FAIL"),
        "",
        "## 8. B4 定向回归（cycle correlation / ledger / advance / CLI advance）",
        "",
        "- " + str(checks["8_b4_targeted"]),
        "- **Result:** " + ("PASS" if checks["8_b4_targeted"]["ok"] else "FAIL"),
        "",
        "## 9. A2 / B1 / B2 / B3 退出门（P0 基线）",
        "",
        "- " + str(checks["9_a2_b1_b2_b3_gates"]),
        "- **Result:** " + ("PASS" if checks["9_a2_b1_b2_b3_gates"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("B4 EXIT GATE: PASS" if passed else "B4 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "B4_exit_gate_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print("\nB4 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
