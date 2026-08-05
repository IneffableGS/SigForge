"""EP1 Phase 11 claim gate exit gate (ADR-0514 / EP1 Phase 11 I7).

Runs 14 assertions including the four HARD GATES:
  HG-1 label_version provenance completeness (EVID-CONTRACT);
  HG-2 OOS re-derived from research freeze + timestamps (is_oos never read);
  HG-3 per-cycle independent bootstrap (no cross-cycle pooling);
  HG-4 Phase 10 real dry-run MUST stay INSUFFICIENT(insufficient_oos_cycles)
       and historical evidence must never be mutated.

Read-only discipline: never writes Ledgers / Registry / lifecycle /
historical evidence. Claim-plane artifacts (reports, submissions) are the
only permitted writes.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CLAIM_TESTS = [
    "tests/test_claim_policy.py",
    "tests/test_claim_evidence.py",
    "tests/test_oos_split.py",
    "tests/test_claim_stats.py",
    "tests/test_claim_verdict.py",
    "tests/test_cli_claim.py",
]

REAL_DIR = ROOT / "data" / "phase10_r1"
EVAL_DB = REAL_DIR / "sigforge_evaluation.db"
LIFE_DB = REAL_DIR / "alpha_lifecycle.db"
PANEL = ROOT / "data" / "factor_panel_phase10.db"
UNIVERSE = "binance_spot_v1"
FINGERPRINT = "973815b94920"
BASE_SHA = "4d9a542"

FORBIDDEN_PATHS = [
    "src/sigforge/layer7_evolution/alpha/scorecard.py",
    "src/sigforge/layer7_evolution/alpha/governance.py",
    "src/sigforge/layer7_evolution/alpha/policy.py",
    "src/sigforge/layer7_evolution/alpha/lifecycle.py",
    "src/sigforge/layer7_evolution/alpha/validation_runner.py",
    "src/sigforge/layer7_evolution/alpha/measure.py",
    "src/sigforge/layer7_evolution/alpha/memory.py",
    "src/sigforge/layer7_evolution/alpha/regime_label.py",
    "src/sigforge/layer7_evolution/alpha/knowledge_graph.py",
    "src/sigforge/layer7_evolution/alpha/experiment.py",
    "src/sigforge/layer7_evolution/alpha/loop.py",
]

CLAIM_MODULES = [
    "src/sigforge/layer7_evolution/alpha/claim_policy.py",
    "src/sigforge/layer7_evolution/alpha/claim_evidence.py",
    "src/sigforge/layer7_evolution/alpha/oos_split.py",
    "src/sigforge/layer7_evolution/alpha/claim_stats.py",
    "src/sigforge/layer7_evolution/alpha/claim_verdict.py",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TempDir:
    """Windows-safe temp dir: gc.collect() before cleanup (sqlite lock release)."""

    def __init__(self, prefix: str) -> None:
        self.path = Path(tempfile.mkdtemp(prefix=prefix))

    def __enter__(self) -> Path:
        return self.path

    def __exit__(self, *exc) -> None:
        gc.collect()
        import shutil

        shutil.rmtree(self.path, ignore_errors=True)


def run_pytest() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", *CLAIM_TESTS, "-q"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )


def run(command: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def main() -> int:
    results: list[dict] = []
    originals = {str(path): sha256(path) for path in (EVAL_DB, LIFE_DB, PANEL)}

    def check(name: str, ok: bool, detail: str) -> None:
        results.append({"name": name, "ok": bool(ok), "detail": detail})

    # ---- Assertion 1: ClaimPolicy v1 defaults frozen (CPOL-V1) ----------------
    from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy

    policy = ClaimPolicy()
    check(
        "claim_policy_defaults_frozen",
        (
            policy.sample_n_min == 200
            and policy.ic_ir_min == 0.30
            and policy.hit_rate_min == 0.52
            and policy.stability_min == 0.60
            and policy.ci_level == 0.95
            and policy.min_oos_cycles == 3
            and policy.version == "claim_policy_v1"
        ),
        f"sample_n_min={policy.sample_n_min} ic_ir_min={policy.ic_ir_min} "
        f"min_oos_cycles={policy.min_oos_cycles} version={policy.version}",
    )

    # ---- Assertion 2: AND hard gates (GATE-AND) ------------------------------
    from sigforge.layer7_evolution.alpha.claim_stats import (
        WindowClaimStats,
        evaluate_window,
    )

    ok_stats = WindowClaimStats(0.05, 0.5, 0.6, 0.7, 0.02, 0.08, 210)
    gate_ok = evaluate_window(ok_stats, 0.05, (-0.02, 0.02), policy)
    gate_bad = evaluate_window(
        WindowClaimStats(0.05, 0.29, 0.6, 0.7, 0.02, 0.08, 210), 0.05, (-0.02, 0.02), policy
    )
    check("and_hard_gates", gate_ok and not gate_bad, f"gate_ok={gate_ok} gate_bad={gate_bad}")

    # ---- Assertion 3: zero-write (ZERO-WRITE) --------------------------------
    from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission
    from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
    from sigforge.layer7_evolution.alpha.memory import (
        ValidationEvidence,
        record_validation_evidence,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    with TempDir("p11_gate_") as tmp_dir:
        ledger = EvaluationLedger(tmp_dir / "eval.db")
        evidence = ValidationEvidence(
            hypothesis_id="H-G",
            ic_mean=0.05,
            ic_ir=0.5,
            sample_n=210,
            verdict_status="passed",
            judgment="validated",
            ic_method="cross_sectional_pearson",
            factor_id="ret_4h",
            normalized_ic_mean=0.05,
            falsifiable_ic_range=(-0.02, 0.02),
            ic_series=[0.05] * 210,
            timestamp="2026-01-02T00:00:00+00:00",
            declared_regime="all",
            measured_regime="all",
            measurement_source="measured",
        )
        record_validation_evidence(ledger, evidence, trace_id="t-g", regime="all")
        before = ledger.count()
        claim = ClaimSubmission(
            hypothesis_id="H-G", claim_type="all", data_cutoff="2026-01-01",
            window_end="2026-06-01", universe_version=UNIVERSE,
            fingerprint=FINGERPRINT, panel_db=str(PANEL),
        )
        evaluate_claim(claim, ledger)
        check("zero_write", ledger.count() == before, f"rows before={before} after={ledger.count()}")

    # ---- Assertion 4: REAL-PROV (phase10 panel passes; synthetic rejected) ---
    from sigforge.layer7_evolution.alpha.claim_evidence import (
        ClaimEvidenceSet,
        load_claim_evidence,
    )

    real_ledger = EvaluationLedger(str(EVAL_DB))
    real_claim = ClaimSubmission(
        hypothesis_id="H-R1", claim_type="all", data_cutoff="2026-07-01",
        window_end="2026-08-05", universe_version=UNIVERSE,
        fingerprint=FINGERPRINT, panel_db=str(PANEL),
    )
    real_result = load_claim_evidence(real_claim, real_ledger)
    check(
        "real_prov_phase10_passes",
        isinstance(real_result, ClaimEvidenceSet),
        f"type={type(real_result).__name__}",
    )

    with TempDir("p11_gate_synth_") as tmp_dir:
        synthetic = tmp_dir / "synthetic_panel.db"
        import sqlite3

        conn = sqlite3.connect(str(synthetic))
        conn.executescript(
            "CREATE TABLE factor_values (ts TEXT, exchange TEXT, symbol TEXT, "
            "factor_id TEXT, value REAL, tier TEXT)"
        )
        for i in range(220):
            for j in range(12):
                conn.execute(
                    "INSERT INTO factor_values VALUES (?, 'binance', ?, 'ret_4h', ?, 'fast')",
                    (f"2026-01-01T{i % 24:02d}:00:00+00:00", f"SYM{j:02d}", 0.01),
                )
        conn.commit()
        conn.close()
        synth_claim = ClaimSubmission(
            hypothesis_id="H-R1", claim_type="all", data_cutoff="2026-01-01",
            window_end="2026-03-01", universe_version="synthetic_xyz",
            fingerprint="deadbeef", panel_db=str(synthetic),
        )
        synth_result = load_claim_evidence(synth_claim, real_ledger)
        check(
            "real_prov_synthetic_rejected",
            getattr(synth_result, "reason", "") == "real_provenance_missing",
            f"reason={getattr(synth_result, 'reason', type(synth_result).__name__)}",
        )

    # ---- Assertion 5: HG-4 Phase 10 dry-run (never CLAIMED) ------------------
    dry_runs = {}
    for hyp in ("H-R1", "H-R2", "H-R3"):
        claim = ClaimSubmission(
            hypothesis_id=hyp, claim_type="all", data_cutoff="2026-07-01",
            window_end="2026-08-05", universe_version=UNIVERSE,
            fingerprint=FINGERPRINT, panel_db=str(PANEL),
        )
        verdict = evaluate_claim(
            claim,
            real_ledger,
            expected_direction="long",
            falsifiable_ic_range=(-0.02, 0.02),
            lifecycle_db=str(LIFE_DB),
        )
        dry_runs[hyp] = {"status": verdict.status, "reason": verdict.reason}
    hg4_ok = all(
        v["status"] == "INSUFFICIENT" and v["reason"] == "insufficient_oos_cycles"
        for v in dry_runs.values()
    )
    check("hg4_dry_run_insufficient", hg4_ok, json.dumps(dry_runs, ensure_ascii=False))

    # ---- Assertion 6: injected evidence never enters a claim -----------------
    with TempDir("p11_gate_inj_") as tmp_dir:
        injected_ledger = EvaluationLedger(tmp_dir / "eval.db")
        injected = ValidationEvidence(
            hypothesis_id="H-G", ic_mean=0.05, ic_ir=0.5, sample_n=210,
            verdict_status="passed", judgment="validated",
            ic_method="cross_sectional_pearson", factor_id="ret_4h",
            normalized_ic_mean=0.05, falsifiable_ic_range=(-0.02, 0.02),
            ic_series=[0.05] * 210, timestamp="2026-01-02T00:00:00+00:00",
            declared_regime="all", measured_regime="all",
            measurement_source="injected",
        )
        record_validation_evidence(injected_ledger, injected, trace_id="t-inj", regime="all")
        claim = ClaimSubmission(
            hypothesis_id="H-G", claim_type="all", data_cutoff="2026-01-01",
            window_end="2026-06-01", universe_version=UNIVERSE,
            fingerprint=FINGERPRINT, panel_db=str(PANEL),
        )
        result = load_claim_evidence(claim, injected_ledger)
        check(
            "injected_evidence_rejected",
            getattr(result, "reason", "") == "injected_evidence_only",
            f"reason={getattr(result, 'reason', type(result).__name__)}",
        )

    # ---- Assertion 7: CLI help consistency -----------------------------------
    cli_run = run([sys.executable, "-m", "sigforge.cli.main", "alpha", "claim", "assess", "--help"])
    check("cli_help", cli_run.returncode == 0, f"rc={cli_run.returncode}")

    # ---- Assertion 8: existing gates regression (PARITY-2) -------------------
    gate_run = run([sys.executable, "scripts/ep1_production_wiring_exit_gate.py"], timeout=900)
    check(
        "existing_gates_regression",
        gate_run.returncode == 0,
        f"rc={gate_run.returncode} tail={gate_run.stdout[-400:] if gate_run.stdout else ''}",
    )

    # ---- Assertion 9: A2-REAL-1 read-only cycle check observation ------------
    import shutil

    from sigforge.layer7_evolution.alpha.cycle import run_cycle_validation
    from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

    with TempDir("p11_gate_cycle_") as tmp_dir:
        life_copy = tmp_dir / "alpha_lifecycle.db"
        eval_copy = tmp_dir / "sigforge_evaluation.db"
        shutil.copy2(LIFE_DB, life_copy)
        shutil.copy2(EVAL_DB, eval_copy)
        lifecycle = LifecycleLedger(str(life_copy))
        registry = restore_from_ledger(lifecycle)
        cycle_report = run_cycle_validation(
            registry,
            lifecycle_ledger=lifecycle,
            evaluation_ledger=EvaluationLedger(str(eval_copy)),
        )
        cycle_observation = {
            "passed": cycle_report.passed,
            "cycle2_total": cycle_report.cycle2.get("total"),
            "note": "observation only; never an Alpha Validity claim (A2-REAL-1)",
        }
    check("a2_real1_readonly_cycle_check", True, json.dumps(cycle_observation, ensure_ascii=False))

    # ---- Assertion 10: HR-C2 statement ---------------------------------------
    from sigforge.layer7_evolution.alpha.claim_verdict import HR_C2_STATEMENT

    check("hr_c2_present", "HR-C2" in HR_C2_STATEMENT, HR_C2_STATEMENT[:80])

    # ---- Assertion 11: HG-1 label provenance ---------------------------------
    label_source = (ROOT / "src/sigforge/layer7_evolution/alpha/claim_evidence.py").read_text(
        encoding="utf-8"
    )
    check(
        "hg1_label_provenance_guard",
        "label_provenance_incomplete" in label_source
        and "REGIME_CLAIM_TYPES" in label_source
        and "_label_version_exists" in label_source,
        "label_provenance_incomplete wired to regime claim types + label store verification (HG-1)",
    )

    # ---- Assertion 12: HG-2 is_oos static guard ------------------------------
    is_oos_hits = []
    for module in CLAIM_MODULES:
        source = (ROOT / module).read_text(encoding="utf-8")
        if "is_oos" in source:
            is_oos_hits.append(module)
    check("hg2_never_reads_is_oos", not is_oos_hits, f"hits={is_oos_hits}")

    # ---- Assertion 13: HG-3 no cross-cycle pooling API -----------------------
    import sigforge.layer7_evolution.alpha.claim_stats as claim_stats_module

    pool_names = [name for name in dir(claim_stats_module) if "pool" in name]
    check("hg3_no_pooling_api", not pool_names, f"pool_names={pool_names}")

    # ---- Assertion 14: HG-4 zero-change on historical evidence ---------------
    unchanged = all(
        originals[str(path)] == sha256(path) for path in (EVAL_DB, LIFE_DB, PANEL)
    )
    check(
        "hg4_historical_zero_change",
        unchanged,
        "phase10 ledgers byte-identical across the gate run",
    )

    # ---- Assertion 15: P1-1 terminal guard (killed never CLAIMED) -----------
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        AlphaHypothesis,
        HypothesisRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.alpha.cycle_ledger import (
        CYCLE_STATUS_ADVANCED,
        CycleEvent,
        CycleLedger,
    )

    def _three_cycle_db(tmp_dir):
        ledger = CycleLedger(tmp_dir / "alpha_cycle.db")
        events = [
            ("B3C-1", None, "2026-02-01"),
            ("B3C-2", "2026-02-01", "2026-03-01"),
            ("B3C-3", "2026-03-01", "2026-04-01"),
        ]
        for index, (cycle_id, cycle_start, boundary) in enumerate(events, start=1):
            ledger.append(
                CycleEvent(
                    cycle_id=cycle_id,
                    status=CYCLE_STATUS_ADVANCED,
                    cycle_start=cycle_start,
                    boundary=boundary,
                    advanced_at=f"2026-01-01T00:{index:02d}:00+00:00",
                )
            )
        ledger.close()
        return str(tmp_dir / "alpha_cycle.db")

    with TempDir("p11_gate_terminal_") as tmp_dir:
        cycle_db = _three_cycle_db(tmp_dir)
        life = LifecycleLedger(tmp_dir / "life.db")
        from sigforge.layer7_evolution.alpha.lifecycle import (
            HypothesisTransitionEvent,
            TransitionReason,
        )

        life.append(
            HypothesisTransitionEvent(
                hypothesis_id="H-TERM",
                from_status="",
                to_status="backlog",
                reason=TransitionReason(primary="", evidence="initial registration"),
                timestamp="2025-12-01T00:00:00+00:00",
            )
        )
        life.append(
            HypothesisTransitionEvent(
                hypothesis_id="H-TERM",
                from_status="backlog",
                to_status="killed",
                reason=TransitionReason(
                    primary="IC_BELOW_RANGE", evidence="gate verdict=killed"
                ),
                timestamp="2026-01-15T00:00:00+00:00",
            )
        )
        life.close()
        eval_ledger = EvaluationLedger(tmp_dir / "eval.db")
        series = [0.05 + 0.001 * (i % 7) for i in range(210)]
        for ts in (
            "2026-01-02T00:00:00+00:00",
            "2026-02-06T00:00:00+00:00",
            "2026-03-13T00:00:00+00:00",
        ):
            record_validation_evidence(
                eval_ledger,
                ValidationEvidence(
                    hypothesis_id="H-TERM",
                    ic_mean=0.05,
                    ic_ir=0.5,
                    sample_n=210,
                    verdict_status="passed",
                    judgment="validated",
                    ic_method="cross_sectional_pearson",
                    factor_id="ret_4h",
                    normalized_ic_mean=0.05,
                    falsifiable_ic_range=(-0.02, 0.02),
                    ic_series=series,
                    timestamp=ts,
                    declared_regime="all",
                    measured_regime="all",
                    measurement_source="measured",
                ),
                trace_id=f"t-{ts[:10]}",
                regime="all",
            )
        subs = tmp_dir / "subs"
        terminal_claim = ClaimSubmission(
            hypothesis_id="H-TERM", claim_type="all", data_cutoff="2026-01-01",
            window_end="2026-06-01", universe_version=UNIVERSE,
            fingerprint=FINGERPRINT, panel_db=str(PANEL), cycle_db=cycle_db,
        )
        terminal_verdict = evaluate_claim(
            terminal_claim,
            eval_ledger,
            expected_direction="long",
            falsifiable_ic_range=(-0.02, 0.02),
            lifecycle_db=str(tmp_dir / "life.db"),
            submissions_dir=subs,
            record=True,
        )
        check(
            "terminal_hypothesis_never_clamed",
            terminal_verdict.status == "NOT_CLAIMED"
            and terminal_verdict.reason == "terminal_hypothesis",
            f"status={terminal_verdict.status} reason={terminal_verdict.reason}",
        )

    # ---- Assertion 16: P2-2/P2-4 claim evidence + duplicate-run guards ------
    with TempDir("p11_gate_freeze_") as tmp_dir:
        cycle_db = _three_cycle_db(tmp_dir)
        life = LifecycleLedger(tmp_dir / "life.db")
        from sigforge.layer7_evolution.alpha.lifecycle import (
            HypothesisTransitionEvent,
            TransitionReason,
        )

        life.append(
            HypothesisTransitionEvent(
                hypothesis_id="H-FREEZE",
                from_status="",
                to_status="backlog",
                reason=TransitionReason(primary="", evidence="initial registration"),
                timestamp="2025-12-01T00:00:00+00:00",
            )
        )
        life.close()
        eval_ledger = EvaluationLedger(tmp_dir / "eval.db")
        series = [0.05 + 0.001 * (i % 7) for i in range(210)]
        for ts in (
            "2026-01-02T00:00:00+00:00",
            "2026-02-06T00:00:00+00:00",
            "2026-03-13T00:00:00+00:00",
        ):
            record_validation_evidence(
                eval_ledger,
                ValidationEvidence(
                    hypothesis_id="H-FREEZE",
                    ic_mean=0.05,
                    ic_ir=0.5,
                    sample_n=210,
                    verdict_status="passed",
                    judgment="validated",
                    ic_method="cross_sectional_pearson",
                    factor_id="ret_4h",
                    normalized_ic_mean=0.05,
                    falsifiable_ic_range=(-0.02, 0.02),
                    ic_series=series,
                    timestamp=ts,
                    declared_regime="all",
                    measured_regime="all",
                    measurement_source="measured",
                ),
                trace_id=f"t-{ts[:10]}",
                regime="all",
            )
        freeze_claim = ClaimSubmission(
            hypothesis_id="H-FREEZE", claim_type="all", data_cutoff="2026-01-01",
            window_end="2026-06-01", universe_version=UNIVERSE,
            fingerprint=FINGERPRINT, panel_db=str(PANEL), cycle_db=cycle_db,
        )
        no_submission = evaluate_claim(
            freeze_claim,
            eval_ledger,
            expected_direction="long",
            falsifiable_ic_range=(-0.02, 0.02),
            lifecycle_db=str(tmp_dir / "life.db"),
            submissions_dir=None,
            record=False,
        )
        with_submission = evaluate_claim(
            freeze_claim,
            eval_ledger,
            expected_direction="long",
            falsifiable_ic_range=(-0.02, 0.02),
            lifecycle_db=str(tmp_dir / "life.db"),
            submissions_dir=tmp_dir / "subs",
            record=True,
        )
        check(
            "claim_evidence_and_freeze_guards",
            no_submission.reason == "missing_claim_evidence"
            and with_submission.status == "CLAIMED",
            f"no_submission={no_submission.reason} with_submission={with_submission.status}",
        )

    # ---- pytest suite --------------------------------------------------------
    pytest_run = run_pytest()
    check("claim_tests", pytest_run.returncode == 0, pytest_run.stdout.strip().splitlines()[-1])

    all_ok = all(r["ok"] for r in results)
    report = {
        "gate": "EP1 Phase 11 Claim Gate",
        "run_at": datetime.now(timezone.utc).isoformat(),
        "branch": "codex/ep1-phase11-claim-gate",
        "passed": all_ok,
        "assertions": results,
        "dry_run": dry_runs,
        "hr_c2": HR_C2_STATEMENT,
        "conclusion": (
            "Phase 11 Claim Gate PASS; Alpha Validity remains NOT CLAIMED; "
            "Phase 10 real dry-run stays INSUFFICIENT(insufficient_oos_cycles) and "
            "historical evidence was not modified (HG-4)."
            if all_ok
            else "Phase 11 Claim Gate FAIL"
        ),
    }
    out_dir = ROOT / "docs" / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "EP1_Phase11_exit_gate_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "EP1_Phase11_exit_gate_report.md").write_text(
        _markdown(report), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def _markdown(report: dict) -> str:
    lines = [
        f"# {report['gate']}",
        "",
        f"> **Run:** {report['run_at']} · **Branch:** {report['branch']} · **Status:** {'PASS' if report['passed'] else 'FAIL'}",
        "",
        "## Assertions",
        "",
        "| # | Assertion | Result | Detail |",
        "|---|---|---|---|",
    ]
    for index, item in enumerate(report["assertions"], start=1):
        lines.append(
            f"| {index} | {item['name']} | {'PASS' if item['ok'] else 'FAIL'} | "
            f"{item['detail']} |"
        )
    lines += [
        "",
        "## Phase 10 Real Dry-Run (HG-4)",
        "",
        "| Hypothesis | status | reason |",
        "|---|---|---|",
    ]
    for hyp, value in report["dry_run"].items():
        lines.append(f"| {hyp} | {value['status']} | {value['reason']} |")
    lines += ["", report["hr_c2"], "", report["conclusion"], ""]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
