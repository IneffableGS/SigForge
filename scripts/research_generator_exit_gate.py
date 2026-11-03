"""B1 Exit Gate - standalone B1 acceptance runner (ADR-0501 section B1 acceptance).

Runs the four frozen B1 acceptance criteria through the real code paths:

  1. Contract stability: the same directive (fixed hash) across 3 rounds keeps
     the batch-internal G1-G3 pass rate >= 90% (records generator_version +
     seed).
  2. Gate soundness: the Human Review Queue only contains GateStatus=PASS
     drafts; ELIMINATED drafts are excluded and their reason codes are
     aggregatable.
  3. Human governance invariant: 100% of Ledger creation events come from
     human approval; each round has a triggerable REJECTED and whole-batch
     veto path (the power is not decorative).
  4. Validation zero-change: M1 targeted tests pass and the fixed-seed
     validation verdict chain matches the frozen I12a parity baseline
     field-by-field (the approve -> registry -> validate path is unchanged).

Usage:
    python scripts/research_generator_exit_gate.py [--data-dir data/research_generator_exit_gate]

Exit code 0 when all four criteria pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import shutil
import subprocess
import sys
from collections import Counter
from contextlib import redirect_stdout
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

import a2_exit_gate as aeg  # real validation path; fixed seeds come from validation_zero_change_baseline
import validation_zero_change_baseline as p0  # frozen-baseline capture harness (fixed seeds 101/202/505)

from sigforge.layer7_evolution.alpha.draft import DraftStore, ReviewState
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = REPO_ROOT / "docs" / "audit" / "parity_baseline" / "b1_validation_baseline.json"

M1_TARGETED_TESTS = [
    "tests/test_generic_ic_measurement.py",
    "tests/test_ic_method_isolation.py",
    "tests/test_validation_policy.py",
    "tests/test_validation_spec.py",
    "tests/test_alpha_gate_hypothesis_semantics.py",
    "tests/test_alpha_memory_view.py",
    "tests/test_alpha_scorecard.py",
]

STABILITY_DIRECTIVE = dict(
    symbols=["BTC/USDT"],
    sources=["funding_zscore", "return_7d", "rsi_14", "volatility_20d", "oi_change_24h"],
    contexts=[],
    budget=10,
    reference_cycle="B1-EXIT",
)
STABILITY_SEEDS = (11, 23, 47)  # 3 fixed seeds, one per round
SOUNDNESS_DIRECTIVE = dict(
    symbols=["BTC/USDT"],
    sources=["ma_crossover"],
    contexts=["volatility"],
    budget=2,
    reference_cycle="B1-EXIT",
)
SOUNDNESS_SEED = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rule_drafts(directive_kwargs: dict, seed: int, memories=None):
    from sigforge.layer7_evolution.alpha.research_agent import generate_drafts

    directive = ResearchDirective(**directive_kwargs)
    return directive, asyncio.run(
        generate_drafts(
            directive, memories=memories or [], seed=seed, use_llm=False
        )
    )


def _builtin_memories():
    from sigforge.layer7_evolution.alpha.memory import build_memory_view

    return build_memory_view(HypothesisRegistry(ledger=LifecycleLedger(":memory:")))


def check_contract_stability() -> dict:
    """Criterion 1: same directive (fixed hash), 3 rounds with distinct fixed
    seeds, batch G1-G3 pass rate >= 90% per round.

    Rounds differ by seed so the >= 90% threshold is falsifiable: the rule
    path is deterministic per (directive, seed) (Q6), so replaying the same
    seed three times would trivially pass. Each round's seed is recorded for
    replay.
    """
    from sigforge.layer7_evolution.alpha.gates import run_machine_gates

    memories = _builtin_memories()
    directive, drafts = _rule_drafts(STABILITY_DIRECTIVE, STABILITY_SEEDS[0], memories=memories)
    generator_version = "research_agent.rule.v0.1"
    if drafts and drafts[0].provenance:
        try:
            generator_version = json.loads(drafts[0].provenance[0]).get(
                "generator_version", generator_version
            )
        except (ValueError, TypeError, IndexError):
            pass
    rounds = []
    for seed in STABILITY_SEEDS:
        directive, drafts = _rule_drafts(STABILITY_DIRECTIVE, seed, memories=memories)
        passed = 0
        for draft in drafts:
            result = run_machine_gates(draft, directive=directive, memories=memories)
            verdicts = result.verdicts[:3]
            if verdicts and all(v.passed for v in verdicts):
                passed += 1
        rate = round(passed / len(drafts), 4) if drafts else 0.0
        rounds.append(
            {"seed": seed, "round_drafts": len(drafts), "g1_g3_passed": passed, "rate": rate}
        )
    ok = bool(drafts) and all(r["rate"] >= 0.9 for r in rounds)
    return {
        "ok": ok,
        "directive_hash": directive.directive_hash(),
        "seeds": list(STABILITY_SEEDS),
        "generator_version": generator_version,
        "rounds": rounds,
    }


def check_gate_soundness() -> dict:
    """Criterion 2: queue only GateStatus=PASS; eliminated share aggregatable."""
    from sigforge.layer7_evolution.alpha.batch import process_batch, queue_projection

    memories = _builtin_memories()
    directive, drafts = _rule_drafts(
        SOUNDNESS_DIRECTIVE, SOUNDNESS_SEED, memories=memories
    )
    result = process_batch(
        drafts, directive=directive, memories=memories, batch_id="B1-EXIT-SOUND"
    )
    survivors = list(result.survivors)
    queue = queue_projection(survivors)
    queue_ids = {d.draft_id for d in queue}
    survivor_ids = {d.draft_id for d in survivors}
    eliminated_ids = {d.draft_id for d in result.eliminated}
    invariant_ok = (
        bool(survivors)
        and queue_ids == survivor_ids
        and not (queue_ids & eliminated_ids)
        and all(
            d.review_state is ReviewState.PENDING
            and d.gate_verdicts
            and all(v.passed for v in d.gate_verdicts)
            for d in queue
        )
    )
    reasons = Counter(d.review_reason or "NO_REASON" for d in result.eliminated)
    return {
        "ok": invariant_ok,
        "directive_hash": directive.directive_hash(),
        "seed": SOUNDNESS_SEED,
        "survivors": len(survivors),
        "eliminated": len(result.eliminated),
        "eliminated_share": round(len(result.eliminated) / len(drafts), 4) if drafts else 0.0,
        "queue_only_pass": invariant_ok,
        "reason_code_distribution": dict(sorted(reasons.items())),
    }


def _capture_cli(data_dir: Path, fn, ns) -> dict:
    with redirect_stdout(io.StringIO()) as buf:
        rc = fn(ns)
    payload = json.loads(buf.getvalue()) if ns.json else {}
    return {"rc": rc, "payload": payload}


def check_human_governance(data_dir: Path) -> dict:
    """Criterion 3: human approval is the only Ledger writer; veto paths live."""
    from sigforge.cli.alpha import (
        cmd_alpha_agent_draft,
        cmd_alpha_approve,
        cmd_alpha_list,
        cmd_alpha_reject,
    )

    def agent_ns(**kw) -> argparse.Namespace:
        base = dict(
            symbols="BTC/USDT", sources="ma_crossover", contexts="volatility",
            budget=2, allowed_lineage="", reference_cycle="B1-EXIT", seed=3,
            no_llm=True, data_dir=str(data_dir), json=True,
        )
        base.update(kw)
        return argparse.Namespace(**base)

    def approve_ns(**kw) -> argparse.Namespace:
        base = dict(draft_id=None, batch=None, author="governor-1",
                    data_dir=str(data_dir), json=True)
        base.update(kw)
        return argparse.Namespace(**base)

    def reject_ns(**kw) -> argparse.Namespace:
        base = dict(draft_id=None, batch=None, veto=False, reason="",
                    author="governor-1", data_dir=str(data_dir), json=True)
        base.update(kw)
        return argparse.Namespace(**base)

    def list_ns() -> argparse.Namespace:
        return argparse.Namespace(data_dir=str(data_dir), json=True, batch=None, group=None)

    # round 1: machine batch generation must not write the Ledger
    _capture_cli(data_dir, cmd_alpha_agent_draft, agent_ns())
    ledger = LifecycleLedger(data_dir / "alpha_lifecycle.db")
    after_machine = ledger.count()
    ledger.close()
    machine_no_write = after_machine == 5  # only the 5 builtin creation events

    # human batch approval is the only writer: H06 creation event from governor
    store = DraftStore(data_dir / "alpha_drafts.json")
    batch_id = store.all()[0].batch_id
    approved = _capture_cli(
        data_dir, cmd_alpha_approve, approve_ns(batch=batch_id)
    )
    decision = approved["payload"]
    ledger = LifecycleLedger(data_dir / "alpha_lifecycle.db")
    events = ledger.events()
    ledger.close()
    approved_hyp_ids = [d.get("hypothesis_id") for d in decision["decisions"]]
    created = [
        e for e in events
        if e.from_status == "" and e.hypothesis_id in approved_hyp_ids
    ]
    human_created = []
    for e in created:
        try:
            evidence = json.loads(e.reason.evidence or "{}")
        except (ValueError, TypeError):
            evidence = {}
        human_created.append(
            {
                "hypothesis_id": e.hypothesis_id,
                "author_of_record": evidence.get("author_of_record"),
                "event": evidence.get("event"),
            }
        )
    created_ids = {c["hypothesis_id"] for c in human_created}
    all_human = (
        bool(human_created)
        and all(
            c["event"] == "draft_approved" and c["author_of_record"] == "governor-1"
            for c in human_created
        )
        and all(e.hypothesis_id in created_ids for e in created)
    )

    # round 2: single-draft REJECTED path keeps terminal state + reason
    _capture_cli(data_dir, cmd_alpha_agent_draft, agent_ns(seed=5))
    store = DraftStore(data_dir / "alpha_drafts.json")
    pending = [d for d in store.all() if d.review_state is ReviewState.PENDING]
    rejected = _capture_cli(
        data_dir, cmd_alpha_reject, reject_ns(draft_id=pending[0].draft_id, reason="low value")
    )
    rejected_kept = rejected["rc"] == 0 and any(
        d.draft_id == pending[0].draft_id
        and d.review_state is ReviewState.REJECTED
        and d.review_reason == "low value"
        for d in DraftStore(data_dir / "alpha_drafts.json").all()
    )

    # round 3: whole-batch veto path rejects every pending item
    _capture_cli(data_dir, cmd_alpha_agent_draft, agent_ns(seed=6))
    store = DraftStore(data_dir / "alpha_drafts.json")
    veto_batch = next(
        d.batch_id for d in store.all()
        if d.review_state is ReviewState.PENDING and d.batch_id != batch_id
    )
    vetoed = _capture_cli(
        data_dir, cmd_alpha_reject,
        reject_ns(batch=veto_batch, veto=True, author="pm-9"),
    )
    veto_kept = vetoed["rc"] == 0 and vetoed["payload"].get("veto") is True and any(
        d.review_state is ReviewState.REJECTED
        and d.review_reason == "vetoed by pm-9"
        for d in DraftStore(data_dir / "alpha_drafts.json").all()
    )
    # audit view still lists rejected / eliminated drafts (list count >= 3)
    listed = _capture_cli(data_dir, cmd_alpha_list, list_ns())
    audit_visible = listed["rc"] == 0 and listed["payload"]["count"] >= 3

    ok = (
        machine_no_write
        and all_human
        and rejected_kept
        and veto_kept
        and audit_visible
    )
    return {
        "ok": ok,
        "machine_no_ledger_write": machine_no_write,
        "ledger_events_after_machine": after_machine,
        "approved_hypothesis_ids": approved_hyp_ids,
        "human_creation_events": human_created,
        "all_creation_events_human": all_human,
        "single_rejected_kept": rejected_kept,
        "batch_veto_kept": veto_kept,
        "audit_view_visible": audit_visible,
        "rejected_reason": "low value",
        "veto_reason": "vetoed by pm-9",
    }


def check_validation_zero_change(data_dir: Path) -> dict:
    """Criterion 4: M1 targeted tests green + fixed-seed parity with I12a.

    Also runs the FULL A2 exit gate as a subprocess (I5 acceptance: the A2
    regression must stay green; the approve->validate probe below is not a
    substitute for the whole A2 cycle run).
    """
    a2_proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "a2_exit_gate.py"),
            "--data-dir",
            str(data_dir / "a2_regression"),
        ],
        capture_output=True, text=True,
    )
    a2_green = a2_proc.returncode == 0

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *M1_TARGETED_TESTS, "-q"],
        capture_output=True, text=True,
    )
    m1_green = proc.returncode == 0

    frozen = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    registry = HypothesisRegistry(ledger=LifecycleLedger(":memory:"))
    window_returns = list(aeg.RETURNS)
    fresh_cases = []
    for hid, (expected, _reason, (mean, std)) in aeg.CYCLE1_CASES.items():
        rec = p0.capture(
            registry, hid, aeg._ics(p0.SEEDS[hid], mean, std, n=250), window_returns
        )
        # validation_zero_change_baseline.main() appends these two fields to the frozen cases;
        # mirror them so the field-by-field parity comparison is exact.
        rec["a2_expected_status"] = expected
        rec["matches_a2_expectation"] = rec["gate_status"] == expected
        fresh_cases.append(rec)
    diffs = []
    for frozen_case, fresh_case in zip(frozen["cases"], fresh_cases):
        for key in frozen_case:
            if frozen_case.get(key) != fresh_case.get(key):
                diffs.append(
                    {
                        "hypothesis_id": fresh_case["hypothesis_id"],
                        "field": key,
                        "frozen": frozen_case.get(key),
                        "fresh": fresh_case.get(key),
                    }
                )
    parity_ok = not diffs and frozen.get("window_returns_hash") == p0._digest(window_returns)

    # approve -> registry -> validate mini-path (a2-style cycle-2, fixed seed)
    from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    lifecycle = LifecycleLedger(data_dir / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision = approve_draft(
        DraftHypothesis(
            draft_id="DR-PARITY",
            source="ob_imbalance",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC consistently negative for 200+ samples in OOS",
            description="parity probe",
            name="parity probe",
            rationale="cycle-2 parity",
            author_of_record="b1-exit-gate",
            symbol="BTC/USDT",
            provenance=("H02",),
            extends_prior="H02",
        ),
        registry,
        author_of_record="b1-exit-gate",
    )
    assert decision.action == "approved", decision
    verify = aeg.validate(
        registry, evaluation, decision.hypothesis_id,
        ics=aeg._ics(606, 0.09, 0.008), expected_status="passed",
    )
    lifecycle.close()

    ok = m1_green and a2_green and parity_ok and verify["gate_status"] == "passed"
    return {
        "ok": ok,
        "a2_exit_gate_regression": "green" if a2_green else "FAIL",
        "m1_targeted_tests": "green" if m1_green else "FAIL",
        "m1_pytest_summary": (proc.stdout or proc.stderr).strip().splitlines()[-1:],
        "parity_cases": len(fresh_cases),
        "parity_diffs": diffs,
        "parity_ok": parity_ok,
        "approve_validate_probe": {
            "hypothesis_id": decision.hypothesis_id,
            "gate_status": verify["gate_status"],
            "judgment": verify["judgment"],
            "ic_mean": verify["ic_mean"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="B1 exit-gate runner (ADR-0501 section B1)")
    parser.add_argument("--data-dir", default="data/research_generator_exit_gate")
    args = parser.parse_args()
    data_dir = _safe_reset_data_dir(Path(args.data_dir))

    checks = {
        "1_contract_stability": check_contract_stability(),
        "2_gate_soundness": check_gate_soundness(),
        "3_human_governance": check_human_governance(data_dir),
        "4_validation_zero_change": check_validation_zero_change(data_dir),
    }
    passed = all(c["ok"] for c in checks.values())

    report = {
        "schema": "b1-exit-gate/v1",
        "run_at": _now(),
        "baseline": str(BASELINE_PATH),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# B1 Exit Gate Report",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** ADR-0501 section B1 acceptance (4 frozen criteria); modeled on `scripts/a2_exit_gate.py`.",
        "> **Parity baseline:** `docs/audit/parity_baseline/b1_validation_baseline.json` (I12a, fixed seeds 101/202/505).",
        "",
        "## 1. Contract stability (same directive, 3 rounds, batch G1-G3 >= 90%)",
        "",
        "- generator_version = `" + checks["1_contract_stability"]["generator_version"]
        + "`; seeds = " + str(checks["1_contract_stability"]["seeds"])
        + "; directive_hash = `" + checks["1_contract_stability"]["directive_hash"] + "`",
    ]
    for r in checks["1_contract_stability"]["rounds"]:
        lines.append("- round seed=" + str(r["seed"]) + ": drafts=" + str(r["round_drafts"])
                     + " g1_g3_passed=" + str(r["g1_g3_passed"]) + " rate=" + str(r["rate"]))
    lines += [
        "- **Result:** " + ("PASS" if checks["1_contract_stability"]["ok"] else "FAIL"),
        "",
        "## 2. Gate soundness (queue only GateStatus=PASS)",
        "",
        "- survivors=" + str(checks["2_gate_soundness"]["survivors"])
        + " eliminated=" + str(checks["2_gate_soundness"]["eliminated"])
        + " eliminated_share=" + str(checks["2_gate_soundness"]["eliminated_share"]),
        "- queue_only_pass = " + str(checks["2_gate_soundness"]["queue_only_pass"]),
        "- reason_code distribution: " + str(checks["2_gate_soundness"]["reason_code_distribution"]),
        "- **Result:** " + ("PASS" if checks["2_gate_soundness"]["ok"] else "FAIL"),
        "",
        "## 3. Human governance invariant (100% creation events from human approval)",
        "",
        "- machine_no_ledger_write = " + str(checks["3_human_governance"]["machine_no_ledger_write"])
        + " (ledger events after machine batch = " + str(checks["3_human_governance"]["ledger_events_after_machine"]) + ", builtin-only)",
        "- approved_hypothesis_ids = " + str(checks["3_human_governance"]["approved_hypothesis_ids"])
        + "; creation events: " + str(checks["3_human_governance"]["human_creation_events"]),
        "- all_creation_events_human = " + str(checks["3_human_governance"]["all_creation_events_human"]),
        "- single REJECTED terminal state kept = " + str(checks["3_human_governance"]["single_rejected_kept"])
        + " (reason=`" + checks["3_human_governance"]["rejected_reason"] + "`)",
        "- whole-batch veto kept = " + str(checks["3_human_governance"]["batch_veto_kept"])
        + " (reason=`" + checks["3_human_governance"]["veto_reason"] + "`)",
        "- audit view visible = " + str(checks["3_human_governance"]["audit_view_visible"]),
        "- **Result:** " + ("PASS" if checks["3_human_governance"]["ok"] else "FAIL"),
        "",
        "## 4. Validation zero-change (M1 targeted + I12a parity)",
        "",
        "- a2_exit_gate regression: " + checks["4_validation_zero_change"]["a2_exit_gate_regression"],
        "- M1 targeted tests: " + checks["4_validation_zero_change"]["m1_targeted_tests"],
        "- parity cases = " + str(checks["4_validation_zero_change"]["parity_cases"])
        + "; diffs = " + str(checks["4_validation_zero_change"]["parity_diffs"])
        + "; parity_ok = " + str(checks["4_validation_zero_change"]["parity_ok"]),
        "- approve->validate probe: " + str(checks["4_validation_zero_change"]["approve_validate_probe"]),
        "- **Result:** " + ("PASS" if checks["4_validation_zero_change"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("B1 EXIT GATE: PASS" if passed else "B1 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "B1_exit_gate_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print("\nB1 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
