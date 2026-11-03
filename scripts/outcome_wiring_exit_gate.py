"""B5 Exit Gate - standalone B5 acceptance runner (ADR-0505 / B5-E1..E5).

Asserts the B5 acceptance criteria through the real code paths on a
deterministic fixture (school-tagged draft approval -> attributed candidate
-> paper_alpha outcome -> outcome settle / reward / rollback / query):

  1. E1 hook usable: paper_alpha -> calibrated reward + bandit_outcome_reward
     written, policy untouched; no outcome -> None + zero writes; counterfactual
     fallback (legacy settle) still usable.
  2. E2 attribution chain: candidate -> attributed_arm derived from creation
     evidence; feedback_eligible keeps only attributed candidates; candidate /
     pool ids never collide with ARM_IDS; None attribution excluded.
  3. E3 reinjection queryable: by trace / hypothesis / arm consistent;
     cumulative reward consistent with bandit_state replay.
  4. E4 rollback: void + checkpoint replay -> rebuilt policy equals
     "never settled"; duplicate void no-op; void-then-settle write-pre
     rejection; append-only history preserved.
  5. E5 zero-change boundary: a2 / b1 / b2 / b3 / b4 exit gates stay green
     (subprocess); B5 targeted bandit / CLI tests stay green.
  6. determinism: two fresh assemblies produce identical assertion dicts.

Usage:
    python scripts/outcome_wiring_exit_gate.py [--data-dir data/outcome_wiring_exit_gate]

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

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.loop import feedback_eligible, run_research_loop
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
from sigforge.layer7_evolution.bandit.outcome_replay import (
    rebuild_policy_from_ledger,
    void_reward,
)
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import (
    EvaluationLedgerRewardHook,
    RewardConfig,
)
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.ledger import EvaluationLedger

B5_TARGETED_TESTS = [
    "tests/test_bandit_outcome_hook.py",
    "tests/test_bandit_recorder.py",
    "tests/test_bandit_outcome_query.py",
    "tests/test_bandit_rollback.py",
    "tests/test_cli_alpha_outcome.py",
    "tests/test_loop_wiring.py",
    "tests/test_cycle_correlation.py",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _template() -> DiscountedLinUCB:
    return DiscountedLinUCB(arms=ARM_IDS, dim=CONTEXT_DIM, alpha=1.0, gamma=0.98)


def _ctx(first: float = 1.0) -> np.ndarray:
    vec = np.zeros(CONTEXT_DIM, dtype=float)
    vec[0] = first
    return vec


def _evidence(hypothesis_id: str, *, ic_mean: float) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=250,
        verdict_status="passed",
        judgment="validated",
        ic_method="cross_sectional_pearson",
        factor_id="funding_rate",
        normalized_ic_mean=ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        timestamp="2026-08-03T00:00:00+00:00",
    )


def _school_draft(
    draft_id: str, *, school: str | None, source: str = "funding_zscore"
) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC negative for 200+ samples in OOS",
        name=f"B5 draft {draft_id}",
        school=school,
    )


def _seed(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    lifecycle = LifecycleLedger(root / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(root / "eval.db")
    decision = approve_draft(
        _school_draft("DR-B5-1", school="school_macro"),
        registry,
        author_of_record="b5-gate",
    )
    hid = decision.hypothesis_id
    registry.update_status(hid, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                           evidence="n=50 < 200")
    registry.update_status(hid, "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")
    record_validation_evidence(evaluation, _evidence(hid, ic_mean=0.15), trace_id="val-b5")
    return {
        "lifecycle": lifecycle,
        "registry": registry,
        "evaluation": evaluation,
        "hypothesis_id": hid,
    }


def _seed_outcome(ledger, trace_id: str, return_pct: float, symbol: str = "BTCUSDT") -> None:
    ledger.append(
        trace_id=trace_id, symbol=symbol, kind="paper_alpha",
        payload={"return_pct": return_pct, "symbol": symbol},
    )


def _recorder(ledger) -> BanditRecorder:
    return BanditRecorder(
        ledger=ledger,
        policy=_template(),
        scorecard=StrategyScorecard(),
        reward_config=RewardConfig(),
    )


def _settle(ledger, trace_id: str, arm: str, hypothesis_id: str) -> None:
    hook = EvaluationLedgerRewardHook(ledger)
    _recorder(ledger).settle_from_outcome(
        trace_id=trace_id, context=_ctx(), symbol="BTCUSDT",
        attributed_arm=arm, hypothesis_id=hypothesis_id, reward_hook=hook,
    )


# --- E1..E5 checks ------------------------------------------------------------


def check_e1(data_dir: Path) -> dict:
    """B5-E1: hook usable; reward layer does not touch policy."""
    seed = _seed(data_dir / "e1")
    ledger = seed["evaluation"]
    _seed_outcome(ledger, "b5-t1", 0.02)
    before = rebuild_policy_from_ledger(ledger, policy=_template())
    hook = EvaluationLedgerRewardHook(ledger)
    reward = hook.reward_from_outcome("b5-t1")
    checks = {
        "reward_calibrated": reward is not None and abs(reward - 0.02) < 1e-9,
        "reward_record_written": ledger.count("bandit_outcome_reward") == 1,
        "policy_untouched_by_reward": (
            rebuild_policy_from_ledger(ledger, policy=_template()) == before
        ),
    }
    before_count = ledger.count("bandit_outcome_reward")
    missing = hook.reward_from_outcome("no-such-trace")
    checks["missing_outcome_returns_none"] = missing is None
    checks["missing_outcome_zero_writes"] = ledger.count("bandit_outcome_reward") == before_count
    recorder = _recorder(ledger)
    recorder.stash(trace_id="cf-1", symbol="BTCUSDT", context=_ctx(), price_at_signal=100.0)
    out = recorder.settle(trace_id="cf-1", price_after=101.0, drawdown=0.0,
                          volatility=0.0, execution_cost=0.0)
    checks["counterfactual_fallback_usable"] = out["reward"] > 0 and ledger.count("bandit_settled") == 1
    seed["lifecycle"].close()
    return {"ok": all(checks.values()), "checks": checks, "reward": reward}


def check_e2(data_dir: Path) -> dict:
    """B5-E2: attribution chain + feedback_eligible gate."""
    seed = _seed(data_dir / "e2")
    registry = seed["registry"]
    evaluation = seed["evaluation"]
    _memories, candidates, pool = run_research_loop(registry, evaluation_ledger=evaluation)
    candidate = candidates[0]
    checks = {
        "attributed_arm_derived": candidate.attributed_arm == "school_macro",
        "feedback_eligible_single": (
            [c.candidate_id for c in feedback_eligible(candidates)] == [candidate.candidate_id]
        ),
        "candidate_ids_not_arms": set(pool.candidate_ids).isdisjoint(set(ARM_IDS)),
    }
    decision2 = approve_draft(
        _school_draft("DR-B5-2", school=None, source="open_interest"),
        registry,
        author_of_record="b5-gate",
    )
    hid2 = decision2.hypothesis_id
    registry.update_status(hid2, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                           evidence="n=50 < 200")
    registry.update_status(hid2, "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")
    record_validation_evidence(evaluation, _evidence(hid2, ic_mean=0.12), trace_id="val-b5-2")
    _m2, candidates2, _p2 = run_research_loop(registry, evaluation_ledger=evaluation)
    by_hid = {c.hypothesis_id: c for c in candidates2}
    checks["unattributed_candidate_arm_none"] = by_hid[hid2].attributed_arm is None
    checks["feedback_eligible_excludes_none"] = (
        hid2 not in [c.hypothesis_id for c in feedback_eligible(candidates2)]
    )
    seed["lifecycle"].close()
    return {"ok": all(checks.values()), "checks": checks}


def check_e3(data_dir: Path) -> dict:
    """B5-E3: reinjection queryable (by trace / hypothesis / arm)."""
    seed = _seed(data_dir / "e3")
    ledger = seed["evaluation"]
    hid = seed["hypothesis_id"]
    _seed_outcome(ledger, "b5-t1", 0.02)
    _seed_outcome(ledger, "b5-t2", 0.03)
    _settle(ledger, "b5-t1", "school_macro", hid)
    _settle(ledger, "b5-t2", "school_macro", hid)
    q = OutcomeQuery(ledger)
    by_trace = q.by_trace("b5-t1")
    by_hyp = q.by_hypothesis(hid)
    by_arm = q.by_arm("school_macro")
    last_state = ledger.by_kind("bandit_state")[-1]["payload"]
    rebuilt = rebuild_policy_from_ledger(ledger, policy=_template())
    checks = {
        "by_trace_applied": by_trace is not None and by_trace["applied_count"] == 1,
        "by_hypothesis_count": by_hyp["settle_count"] == 2,
        "by_arm_count": by_arm["settle_count"] == 2,
        "cumulative_reward": abs(by_arm["cumulative_reward"] - 0.05) < 1e-9,
        "consistent_with_checkpoint_replay": rebuilt == last_state,
    }
    seed["lifecycle"].close()
    return {"ok": all(checks.values()), "checks": checks}


def _settle_rejected(ledger) -> bool:
    hook = EvaluationLedgerRewardHook(ledger)
    try:
        _recorder(ledger).settle_from_outcome(
            trace_id="b5-t1", context=_ctx(), symbol="BTCUSDT",
            attributed_arm="school_macro", hypothesis_id="H-void", reward_hook=hook,
        )
    except ValueError:
        return True
    return False


def check_e4(data_dir: Path) -> dict:
    """B5-E4: rollback (void + checkpoint replay + idempotent + append-only + write-pre reject)."""
    seed = _seed(data_dir / "e4")
    ledger = seed["evaluation"]
    hid = seed["hypothesis_id"]
    _seed_outcome(ledger, "b5-t1", 0.02)
    _seed_outcome(ledger, "b5-t2", 0.03)
    _settle(ledger, "b5-t1", "school_macro", hid)
    _settle(ledger, "b5-t2", "school_macro", hid)

    ref_seed = _seed(data_dir / "e4-ref")
    ref_ledger = ref_seed["evaluation"]
    _seed_outcome(ref_ledger, "b5-t2", 0.03)
    _settle(ref_ledger, "b5-t2", "school_macro", hid)
    ref_state = rebuild_policy_from_ledger(ref_ledger, policy=_template())

    history_before = [(r["kind"], r["payload"]) for r in ledger.by_trace("b5-t1")]
    wrote = void_reward(ledger, trace_id="b5-t1", reason="bad outcome")
    rebuilt = rebuild_policy_from_ledger(ledger, policy=_template())
    checks = {
        "void_written": wrote is True,
        "replay_matches_never_settled": rebuilt == ref_state,
        "duplicate_void_noop": void_reward(ledger, trace_id="b5-t1", reason="again") is False,
        "void_count_stable": ledger.count("bandit_reward_void") == 1,
        "append_only_history": (
            [(r["kind"], r["payload"]) for r in ledger.by_trace("b5-t1")][:-1] == history_before
        ),
        "settle_after_void_rejected": _settle_rejected(ledger),
    }
    seed["lifecycle"].close()
    ref_seed["lifecycle"].close()
    return {"ok": all(checks.values()), "checks": checks}


def check_determinism(data_dir: Path) -> dict:
    """Two fresh assemblies produce identical assertion dicts."""

    def run_once(tag: str) -> dict:
        results = {
            "e1": check_e1(data_dir / tag),
            "e2": check_e2(data_dir / tag),
            "e3": check_e3(data_dir / tag),
            "e4": check_e4(data_dir / tag),
        }
        return {k: v["checks"] for k, v in results.items()}

    first = run_once("det-a")
    second = run_once("det-b")
    return {"ok": first == second, "identical": first == second}


def _run_pytest(files: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *files, "-q"],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=900,
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:]
    summary = [re.sub(r" in \d+\.\d+s$", "", line) for line in tail]
    return {"ok": proc.returncode == 0, "summary": summary, "rc": proc.returncode}


def check_regression_gates(data_dir: Path) -> dict:
    """B5-E5 regression: a2 / b1 / b2 / b3 / b4 exit gates stay green (subprocess)."""
    results = {}
    for name, script in (
        ("a2_exit_gate", "a2_exit_gate.py"),
        ("research_generator_exit_gate", "research_generator_exit_gate.py"),
        ("knowledge_graph_exit_gate", "knowledge_graph_exit_gate.py"),
        ("automated_experimentation_exit_gate", "automated_experimentation_exit_gate.py"),
        ("continuous_learning_exit_gate", "continuous_learning_exit_gate.py"),
    ):
        cmd = [sys.executable, str(REPO_ROOT / "scripts" / script), "--data-dir", str(data_dir / name)]
        if name in ("knowledge_graph_exit_gate", "automated_experimentation_exit_gate", "continuous_learning_exit_gate"):
            cmd.append("--skip-pytest")
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=1800)
        results[name] = {"rc": proc.returncode, "green": proc.returncode == 0}
    ok = all(r["green"] for r in results.values())
    return {"ok": ok, "gates": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="B5 exit-gate runner (ADR-0505)")
    parser.add_argument("--data-dir", default="data/outcome_wiring_exit_gate")
    parser.add_argument(
        "--skip-pytest",
        action="store_true",
        help="skip subprocess pytest checks (B5 targeted) and a2/b1/b2/b3/b4 gate runs",
    )
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
        # fresh state per run: ledger/cycle fixtures are append-only, a stale
        # data dir would double-append and break E3/E4 determinism.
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
        "1_e1_hook_usable": check_e1(data_dir),
        "2_e2_attribution_chain": check_e2(data_dir),
        "3_e3_queryable": check_e3(data_dir),
        "4_e4_rollback": check_e4(data_dir),
        "5_determinism": check_determinism(data_dir),
    }
    if args.skip_pytest:
        checks["6_b5_targeted"] = {"ok": True, "skipped": True}
        checks["7_five_gates"] = {"ok": True, "skipped": True}
    else:
        checks["6_b5_targeted"] = _run_pytest(B5_TARGETED_TESTS)
        checks["7_five_gates"] = check_regression_gates(data_dir)

    passed = all(c["ok"] for c in checks.values())
    report = {
        "schema": "b5-exit-gate/v1",
        "run_at": _now(),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# B5 Exit Gate Report",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** ADR-0505 BC-1..BC-7 · B5-E1~E5 · G-1..G-4（2026-08-04 冻结）· fixture = school 归属 draft -> attributed candidate -> paper_alpha outcome 全链路。",
        "",
        "## 1. B5-E1 hook 可用（paper_alpha -> 校准奖励 -> bandit_outcome_reward 落账；policy 零变化；无 outcome -> None + counterfactual 兜底）",
        "",
        "- reward: " + str(checks["1_e1_hook_usable"].get("reward")),
        "- checks: " + str(checks["1_e1_hook_usable"]["checks"]),
        "- **Result:** " + ("PASS" if checks["1_e1_hook_usable"]["ok"] else "FAIL"),
        "",
        "## 2. B5-E2 归属链（candidate -> attributed_arm 由 creation evidence 派生；feedback_eligible 只含归属候选；候选 id 永不与 ARM_IDS 碰撞）",
        "",
        "- checks: " + str(checks["2_e2_attribution_chain"]["checks"]),
        "- **Result:** " + ("PASS" if checks["2_e2_attribution_chain"]["ok"] else "FAIL"),
        "",
        "## 3. B5-E3 回注可查询（by trace / hypothesis / arm；累计奖励与 bandit_state 重放一致）",
        "",
        "- checks: " + str(checks["3_e3_queryable"]["checks"]),
        "- **Result:** " + ("PASS" if checks["3_e3_queryable"]["ok"] else "FAIL"),
        "",
        "## 4. B5-E4 可回滚（void 标记 + checkpoint replay；重复 void no-op；void 后回注写前拒绝；append-only 历史保留）",
        "",
        "- checks: " + str(checks["4_e4_rollback"]["checks"]),
        "- **Result:** " + ("PASS" if checks["4_e4_rollback"]["ok"] else "FAIL"),
        "",
        "## 5. 确定性（同 fixture 重跑，断言字典一致）",
        "",
        "- identical: " + str(checks["5_determinism"]["ok"]),
        "- **Result:** " + ("PASS" if checks["5_determinism"]["ok"] else "FAIL"),
        "",
        "## 6. B5 定向回归（hook / recorder / query / rollback / CLI / loop wiring / cycle correlation）",
        "",
        "- " + str(checks["6_b5_targeted"]),
        "- **Result:** " + ("PASS" if checks["6_b5_targeted"]["ok"] else "FAIL"),
        "",
        "## 7. A2 / B1 / B2 / B3 / B4 五退出门（subprocess 回归；B5-E5 零改动边界）",
        "",
        "- " + str(checks["7_five_gates"]),
        "- **Result:** " + ("PASS" if checks["7_five_gates"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("B5 EXIT GATE: PASS" if passed else "B5 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "B5_exit_gate_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print("\nB5 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())