"""B3 Exit Gate - standalone B3 acceptance runner (ADR-0503 BE-1..BE-8 / B3-E1..E5).

Asserts the B3 acceptance criteria through the real code paths on a
deterministic fixture (builtins H01-H05 + NEW_SOURCE open_interest directive,
same assembly family as the unit fixtures):

  1. E1 orchestration: single round directive -> batch -> queue -> human
     approval injection (approve_draft author_of_record) -> auto-validate ->
     memory write-back -> cycle digest; all transitions from Ledger append;
     no new storage files.
  2. E2 budget: budget=N yields <= N queued drafts; round digest 3-field
     summary (generated / filtered / queued) + cycle digest passed/killed/backlog.
  3. E3 idempotent replay: same directive + seed -> same batch; resume after a
     full cycle does not duplicate Ledger rows; --dry-run zero writes
     (Ledger / DraftStore / EvaluationLedger counts unchanged; CLI subprocess).
  4. E4 schedule gates: min_interval / max_concurrent_cycles / max_rounds
     effective; over-limit rejections are side-effect free; cycle id format
     always enforced.
  5. E5 zero-change boundary: M1 + B3 targeted tests green; B1/B2 exit gates
     green (subprocess regression); approve->validate fixed-seed parity with
     the A2 harness.
  6. Determinism: two fresh assemblies with the same seed produce identical
     round signatures.

Usage:
    python scripts/automated_experimentation_exit_gate.py [--data-dir data/automated_experimentation_exit_gate]

Exit code 0 when all checks pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.a2_exit_gate import RETURNS, _ics, validate as a2_validate

from sigforge.layer7_evolution.alpha.draft import DraftStore, approve_draft
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    evaluate_schedule,
    run_experiment,
    run_round,
    simulate_experiment,
    validate_cycle_id,
)
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.ledger import EvaluationLedger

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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def _env(data_dir: Path, tag: str):
    data_dir.mkdir(parents=True, exist_ok=True)
    lifecycle = LifecycleLedger(data_dir / f"life_{tag}.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(data_dir / f"eval_{tag}.db")
    store = DraftStore(data_dir / f"drafts_{tag}.json")
    return lifecycle, registry, evaluation, store


def _approve(registry):
    def cb(draft):
        return approve_draft(
            draft, registry, memories=build_memory_view(registry), author_of_record="reviewer"
        )

    return cb


def _injected_validate_hook(registry, evaluation):
    """Injected Measurement Evidence hook (ADR-0511): fixed-seed IC injection
    via run_validation, preserving the deterministic B3 behavior."""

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


def _ledger_rows(lifecycle: LifecycleLedger, registry: HypothesisRegistry) -> int:
    return sum(len(lifecycle.events(h.hypothesis_id)) for h in registry.all())


def check_e1(data_dir: Path) -> dict:
    """B3-E1: two-round full chain with human approval injection + canonical validation.

    Production semantics (ADR-0507 AD-3 / ADR-0511): round 1 approves drafts
    (W2, no in-round validation); round 2's round-start snapshot auto-validates
    the newly approved backlog via injected measurement evidence. The legacy
    "approve then validate in the same round" behavior is replaced by the
    canonical round-start snapshot loop.
    """
    root = data_dir / "e1"
    lifecycle, registry, evaluation, store = _env(root, "x")
    try:
        result = run_experiment(
            directive=_directive(),
            registry=registry,
            evaluation=evaluation,
            config=ExperimentConfig(max_rounds=2),
            store=store,
            cycle_id="B3C-1",
            seed=7,
            approval_callback=_approve(registry),
            validate_hook=_injected_validate_hook(registry, evaluation),
        )
        round0 = result.rounds[0]  # approval round
        round1 = result.rounds[1]  # snapshot validation round
        approved = list(round0.approved_ids)
        transitions = {
            hid: [(e.from_status, e.to_status, e.reason.primary) for e in lifecycle.events(hid)]
            for hid in approved
        }
        expected = [
            ("", "backlog", ""),
            ("backlog", "validating", "SAMPLE_INSUFFICIENT"),
            ("validating", "passed", "GATE_PASSED"),
        ]
        approved_evidence = {
            hid: any(
                r["payload"].get("hypothesis_id") == hid
                for r in evaluation.by_kind("alpha_validation")
            )
            for hid in approved
        }
        checks = {
            "schedule_passed": result.schedule["passed"] is True,
            "rounds_2": len(result.rounds) == 2,
            "generated_2": round0.generated == 2,
            "queued_2": round0.queued == 2,
            "approved_2": len(approved) == 2,
            "validated_2": all(h in round1.validated_ids for h in approved),
            "status_passed": all(registry.get(h).status == "passed" for h in approved),
            "ledger_transitions": all(transitions[h] == expected for h in approved),
            "evidence_for_approved": all(approved_evidence.values()),
            "no_new_storage": set(p.name for p in root.iterdir()) == {
                "life_x.db",
                "eval_x.db",
                "drafts_x.json",
            },
        }
        return {"ok": all(checks.values()), "checks": checks, "approved": approved}
    finally:
        lifecycle.close()


def check_e2(data_dir: Path) -> dict:
    """B3-E2: budget=N yields <= N queued drafts; 3-field round summary + digest."""
    checks: dict = {}
    for budget, expected in ((1, 1), (3, 2)):
        root = data_dir / f"e2_b{budget}"
        lifecycle, registry, evaluation, store = _env(root, "x")
        try:
            r = run_round(
                directive=_directive(budget=budget),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            checks[f"budget_{budget}_generated"] = r.generated == expected
            checks[f"budget_{budget}_queued_le"] = r.queued <= budget
            checks[f"budget_{budget}_round_fields"] = (
                isinstance(r.generated, int)
                and isinstance(r.filtered, int)
                and isinstance(r.queued, int)
            )
            checks[f"budget_{budget}_digest_3fields"] = all(
                k in r.digest for k in ("passed", "killed", "backlog")
            )
        finally:
            lifecycle.close()
    return {"ok": all(checks.values()), "checks": checks}


def check_e3(data_dir: Path) -> dict:
    """B3-E3: deterministic replay + resume without duplicate writes + --dry-run zero writes."""
    root = data_dir / "e3"
    lifecycle, registry, evaluation, store = _env(root, "x")
    try:
        kwargs = dict(
            directive=_directive(),
            registry=registry,
            evaluation=evaluation,
            config=ExperimentConfig(),
            store=store,
            cycle_id="B3C-1",
            seed=7,
        )
        r1 = run_round(**kwargs)
        r2 = run_round(**kwargs)
        replay_same = (
            r1.batch_id == r2.batch_id
            and r1.queue_ids == r2.queue_ids
            and r1.generated == r2.generated == 2
            and _ledger_rows(lifecycle, registry) == 5
            and len(store.all()) == 2
        )

        # full cycle: approval round (W2) then round-start snapshot validation
        # (production two-round semantics, ADR-0507 AD-3 / ADR-0511).
        r3 = run_round(**kwargs, approval_callback=_approve(registry))
        assert len(r3.approved_ids) == 2
        for draft in store.all():
            store.remove(draft.draft_id)
        r3b = run_round(**kwargs, validate_hook=_injected_validate_hook(registry, evaluation))
        assert len(r3b.validated_ids) >= 2
        rows_full = _ledger_rows(lifecycle, registry)
        eval_full = evaluation.count()

        # resume: everything is terminal/known -> zero candidates, zero writes
        r4 = run_round(**kwargs, validate_hook=_injected_validate_hook(registry, evaluation))
        resume_no_dup = (
            r4.generated == 0
            and r4.queued == 0
            and r4.approved_ids == ()
            and _ledger_rows(lifecycle, registry) == rows_full
            and evaluation.count() == eval_full
            and len(store.all()) == 0
        )

        # dry-run simulation: zero writes (no EvaluationLedger, no DraftStore, no transitions)
        root_dry = data_dir / "e3_dry"
        root_dry.mkdir(parents=True, exist_ok=True)
        life_dry = LifecycleLedger(root_dry / "alpha_lifecycle.db")
        reg_dry = HypothesisRegistry(ledger=life_dry)
        try:
            sim = simulate_experiment(
                directive=_directive(),
                registry=reg_dry,
                config=ExperimentConfig(),
                cycle_id="B3C-1",
                seed=7,
                evaluation=None,
            )
            dry_ok = (
                sim.schedule["passed"] is True
                and len(sim.rounds) == 1
                and sim.rounds[0].generated == 2
                and life_dry.count() == 5
                and set(p.name for p in root_dry.iterdir()) == {"alpha_lifecycle.db"}
            )
        finally:
            life_dry.close()

        # CLI-level dry-run (real argv path)
        root_cli = data_dir / "e3_cli"
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "sigforge.cli.main",
                "alpha",
                "experiment",
                "run",
                "--cycle",
                "B3C-1",
                "--sources",
                "open_interest",
                "--budget",
                "3",
                "--seed",
                "7",
                "--dry-run",
                "--json",
                "--data-dir",
                str(root_cli),
            ],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
        )
        cli_dry_ok = (
            proc.returncode == 0
            and not (root_cli / "sigforge_evaluation.db").exists()
            and not (root_cli / "alpha_drafts.json").exists()
        )

        checks = {
            "replay_same_batch": replay_same,
            "resume_no_duplicate_writes": resume_no_dup,
            "dry_run_simulation_zero_write": dry_ok,
            "cli_dry_run_zero_write": cli_dry_ok,
        }
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "replay": {"batch_id": r1.batch_id, "queue_ids": list(r1.queue_ids)},
            "rows": {"before_full": 5, "full": rows_full, "after_resume": _ledger_rows(lifecycle, registry)},
            "cli_rc": proc.returncode,
        }
    finally:
        lifecycle.close()


def check_e4(data_dir: Path) -> dict:
    """B3-E4: schedule gates effective with zero side effects; cycle id enforced."""
    root = data_dir / "e4"
    lifecycle, registry, evaluation, store = _env(root, "x")
    try:
        # concurrency gate: over-limit -> reject with zero side effects
        rejected = run_experiment(
            directive=_directive(),
            registry=registry,
            evaluation=evaluation,
            config=ExperimentConfig(),
            store=store,
            cycle_id="B3C-1",
            seed=7,
            active_runs=1,
        )
        concurrency_ok = (
            rejected.rounds == ()
            and rejected.schedule["passed"] is False
            and "concurrency" in rejected.schedule["reason"]
            and evaluation.count() == 0
            and len(store.all()) == 0
            and _ledger_rows(lifecycle, registry) == 5
        )

        # frequency gate (pure evaluate_schedule with injected clock)
        freq = evaluate_schedule(
            ExperimentConfig(min_interval_seconds=60),
            last_run_at="2026-08-04T00:00:00+00:00",
            now="2026-08-04T00:00:30+00:00",
        )
        freq_ok = freq.passed is False and "frequency" in freq.reason

        # max_rounds bounds the round loop (round_index outside range -> ValueError)
        bounded = True
        try:
            run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(max_rounds=1),
                store=store,
                cycle_id="B3C-1",
                seed=7,
                round_index=2,
            )
            bounded = False
        except ValueError:
            pass

        # cycle id format: hard rejection before any write
        format_ok = True
        try:
            run_experiment(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B1-EXIT",
                seed=7,
            )
            format_ok = False
        except ValueError:
            pass
        after_bad = (
            evaluation.count() == 0
            and len(store.all()) == 0
            and _ledger_rows(lifecycle, registry) == 5
        )

        # cycle_start derivation (BE-4 / I6): fresh digest boundary is None
        # (M5 single-cycle degradation); after a full cycle the boundary equals
        # the latest terminal event timestamp and scopes the next digest.
        from sigforge.layer7_evolution.alpha.memory import cycle_digest, cycle_start_from_memories

        root_cs = data_dir / "e4_cs"
        life_cs, reg_cs, eval_cs, store_cs = _env(root_cs, "x")
        try:
            fresh = run_round(
                directive=_directive(),
                registry=reg_cs,
                evaluation=eval_cs,
                config=ExperimentConfig(),
                store=store_cs,
                cycle_id="B3C-1",
                seed=7,
            )
            fresh_none = fresh.digest["cycle_start"] is None
            full = run_round(
                directive=_directive(),
                registry=reg_cs,
                evaluation=eval_cs,
                config=ExperimentConfig(),
                store=store_cs,
                cycle_id="B3C-1",
                seed=7,
                approval_callback=_approve(reg_cs),
            )
            full_v = run_round(
                directive=_directive(),
                registry=reg_cs,
                evaluation=eval_cs,
                config=ExperimentConfig(),
                store=store_cs,
                cycle_id="B3C-1",
                seed=7,
                validate_hook=_injected_validate_hook(reg_cs, eval_cs),
            )
            memories = build_memory_view(reg_cs)
            boundary = cycle_start_from_memories(memories)
            h07 = next(m for m in memories if m.hypothesis_id == "H07")
            derived_ok = boundary == h07.lifecycle[-1].timestamp
            scoped_ok = cycle_digest(memories, cycle_start=boundary)["passed"] == ["H07"]
            cycle_start_ok = fresh_none and derived_ok and scoped_ok
        finally:
            life_cs.close()

        checks = {
            "concurrency_reject_zero_side_effects": concurrency_ok,
            "frequency_reject": freq_ok,
            "max_rounds_bounds": bounded,
            "cycle_format_hard_reject": format_ok,
            "bad_cycle_zero_side_effects": after_bad,
            "cycle_start_derivation": cycle_start_ok,
        }
        return {"ok": all(checks.values()), "checks": checks}
    finally:
        lifecycle.close()


def check_e5(data_dir: Path) -> dict:
    """B3-E5: approve->validate fixed-seed parity with A2 harness."""
    parity: dict = {}
    for hypothesis_id, expected, ic_mean, ic_std, seed in (
        ("H01", "passed", 0.10, 0.008, 11),
        ("H02", "killed", 0.005, 0.003, 22),
    ):
        ics = _ics(seed, ic_mean, ic_std)

        life_a = LifecycleLedger(data_dir / f"e5_a2_{hypothesis_id}.db")
        reg_a = HypothesisRegistry(ledger=life_a)
        eval_a = EvaluationLedger(data_dir / f"e5_ae_{hypothesis_id}.db")
        try:
            a2 = a2_validate(reg_a, eval_a, hypothesis_id, ics=ics, expected_status=expected)
            events_a = [
                (e.from_status, e.to_status, e.reason.primary) for e in life_a.events(hypothesis_id)
            ]
        finally:
            life_a.close()

        life_b = LifecycleLedger(data_dir / f"e5_b3_{hypothesis_id}.db")
        reg_b = HypothesisRegistry(ledger=life_b)
        eval_b = EvaluationLedger(data_dir / f"e5_be_{hypothesis_id}.db")
        try:
            b3 = run_validation(
                reg_b, eval_b,
                hypothesis_id=hypothesis_id,
                source_spec=SourceSpec.for_factor(
                    reg_b.get(hypothesis_id).source  # type: ignore[union-attr]
                ),
                window_returns=RETURNS,
                ics=ics,
            )
            events_b = [
                (e.from_status, e.to_status, e.reason.primary) for e in life_b.events(hypothesis_id)
            ]
        finally:
            life_b.close()

        parity[f"{hypothesis_id}_{expected}"] = (
            all(
                getattr(b3, k) == a2[k]
                for k in ("gate_status", "judgment", "ic_mean", "normalized_ic_mean", "sample_n")
            )
            and events_b == events_a
            and b3.status_after == expected
            and b3.reason_primary == events_a[-1][2]
        )
    return {"ok": all(parity.values()), "parity": parity}


def check_determinism(data_dir: Path) -> dict:
    """Fixed-seed determinism: two fresh assemblies produce identical round signatures."""
    def run_once(tag: str):
        root = data_dir / f"det_{tag}"
        lifecycle, registry, evaluation, store = _env(root, "x")
        try:
            r = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            return (r.batch_id, r.queue_ids, r.generated, r.queued)
        finally:
            lifecycle.close()

    first = run_once("a")
    second = run_once("b")
    return {
        "ok": first == second,
        "first": list(first),
        "second": list(second),
    }


def _run_pytest(files: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *files, "-q"],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:]
    # strip pytest timing so two runs produce byte-identical reports (B3-I8 determinism)
    summary = [re.sub(r" in \d+\.\d+s$", "", line) for line in tail]
    return {"ok": proc.returncode == 0, "summary": summary, "rc": proc.returncode}


def check_regression_gates(data_dir: Path) -> dict:
    """B3-E5 regression: B1/B2 exit gates still green (P0 baseline precondition)."""
    results = {}
    for name, script in (
        ("research_generator_exit_gate", "research_generator_exit_gate.py"),
        ("knowledge_graph_exit_gate", "knowledge_graph_exit_gate.py"),
    ):
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / script), "--data-dir", str(data_dir / name)],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
        )
        results[name] = {"rc": proc.returncode, "green": proc.returncode == 0}
    ok = all(r["green"] for r in results.values())
    return {"ok": ok, "gates": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="B3 exit-gate runner (ADR-0503)")
    parser.add_argument("--data-dir", default="data/automated_experimentation_exit_gate")
    parser.add_argument(
        "--skip-pytest",
        action="store_true",
        help="skip subprocess pytest checks (M1 / B3 targeted) and B1/B2 gate subprocess runs",
    )
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    checks = {
        "1_e1_orchestration": check_e1(data_dir),
        "2_e2_budget": check_e2(data_dir),
        "3_e3_replay_resume_dryrun": check_e3(data_dir),
        "4_e4_schedule_gates": check_e4(data_dir),
        "5_e5_parity": check_e5(data_dir),
        "6_determinism": check_determinism(data_dir),
    }
    if args.skip_pytest:
        checks["7_m1_targeted"] = {"ok": True, "skipped": True}
        checks["8_b3_targeted"] = {"ok": True, "skipped": True}
        checks["9_b1_b2_gates"] = {"ok": True, "skipped": True}
    else:
        checks["7_m1_targeted"] = _run_pytest(M1_TARGETED_TESTS)
        checks["8_b3_targeted"] = _run_pytest(B3_TARGETED_TESTS)
        checks["9_b1_b2_gates"] = check_regression_gates(data_dir)

    passed = all(c["ok"] for c in checks.values())
    report = {
        "schema": "b3-exit-gate/v1",
        "run_at": _now(),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# B3 Exit Gate Report",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** ADR-0503 BE-1..BE-8（v0.3, BF-1 方案 A）+ B3-E1~E5；fixture = builtins H01-H05 + NEW_SOURCE open_interest directive（固定种子，与单测同族装配）.",
        "",
        "## 1. B3-E1 编排可用（单轮全链路 + 审批注入 + 零新存储）",
        "",
        "- approved: " + str(checks["1_e1_orchestration"].get("approved")),
        "- checks: " + str(checks["1_e1_orchestration"]["checks"]),
        "- **Result:** " + ("PASS" if checks["1_e1_orchestration"]["ok"] else "FAIL"),
        "",
        "## 2. B3-E2 预算执行（budget 截断 + 三字段摘要）",
        "",
        "- checks: " + str(checks["2_e2_budget"]["checks"]),
        "- **Result:** " + ("PASS" if checks["2_e2_budget"]["ok"] else "FAIL"),
        "",
        "## 3. B3-E3 幂等可重放（重放同 batch + 续跑不重复写 + --dry-run 零写入）",
        "",
        "- replay batch: " + str(checks["3_e3_replay_resume_dryrun"].get("replay")),
        "- rows: " + str(checks["3_e3_replay_resume_dryrun"].get("rows")),
        "- cli_rc: " + str(checks["3_e3_replay_resume_dryrun"].get("cli_rc")),
        "- checks: " + str(checks["3_e3_replay_resume_dryrun"]["checks"]),
        "- **Result:** " + ("PASS" if checks["3_e3_replay_resume_dryrun"]["ok"] else "FAIL"),
        "",
        "## 4. B3-E4 频率 / 并发 / 轮次门（超限零副作用拒绝）",
        "",
        "- checks: " + str(checks["4_e4_schedule_gates"]["checks"]),
        "- **Result:** " + ("PASS" if checks["4_e4_schedule_gates"]["ok"] else "FAIL"),
        "",
        "## 5. B3-E5 approve→validate 固定种子 parity 与 A2 一致",
        "",
        "- parity: " + str(checks["5_e5_parity"]["parity"]),
        "- **Result:** " + ("PASS" if checks["5_e5_parity"]["ok"] else "FAIL"),
        "",
        "## 6. 确定性（相同 seed 两次装配 round 签名一致）",
        "",
        "- first: " + str(checks["6_determinism"]["first"])
        + "; second: " + str(checks["6_determinism"]["second"]),
        "- **Result:** " + ("PASS" if checks["6_determinism"]["ok"] else "FAIL"),
        "",
        "## 7. M1 定向测试（验证引擎零改动）",
        "",
        "- " + str(checks["7_m1_targeted"]),
        "- **Result:** " + ("PASS" if checks["7_m1_targeted"]["ok"] else "FAIL"),
        "",
        "## 8. B3 定向测试（7 文件：config + parity + round + digest + replay + gates + CLI）",
        "",
        "- " + str(checks["8_b3_targeted"]),
        "- **Result:** " + ("PASS" if checks["8_b3_targeted"]["ok"] else "FAIL"),
        "",
        "## 9. B1 / B2 exit gates（P0 baseline precondition 回归）",
        "",
        "- research_generator_exit_gate = " + str(checks["9_b1_b2_gates"].get("gates", {}).get("research_generator_exit_gate", "skipped"))
        + "; knowledge_graph_exit_gate = " + str(checks["9_b1_b2_gates"].get("gates", {}).get("knowledge_graph_exit_gate", "skipped")),
        "- **Result:** " + ("PASS" if checks["9_b1_b2_gates"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("B3 EXIT GATE: PASS" if passed else "B3 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "B3_exit_gate_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print("\nB3 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())