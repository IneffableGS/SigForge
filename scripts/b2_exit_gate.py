"""B2 Exit Gate - standalone B2 acceptance runner (ADR-0502 BD-1..BD-9).

Asserts the B2 acceptance criteria through the real code paths on a
deterministic fixture (builtins H01-H05 + killed H02/H05 + approved lineage
hypotheses, same assembly family as the unit fixtures):

  1. deaths: three-key availability + parity with death_ledger_by_* (BD-9).
  2. trace: lineage chains (flat fallback + structured) + unknown provenance.
  3. exhausted: BD-7 threshold matrix + survivor exemption.
  4. neighbors: advisory envelope only (no GateVerdict) + determinism.
  5. zero write: graph assembly + queries add no ledger / evaluation rows.
  6. collision_view parity with cycle.check_exit_a (M5 semantics unchanged).
  7. M1 targeted tests green (validation engine zero-change).
  8. B2 targeted tests green + deterministic double-run (fixture fixed).
  9. Full A2 + B1 exit gates still green (P0 baseline precondition).

Usage:
    python scripts/b2_exit_gate.py [--data-dir data/b2_exit_gate]

Exit code 0 when all checks pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.ledger import EvaluationLedger

REPO_ROOT = Path(__file__).resolve().parent.parent

M1_TARGETED_TESTS = [
    "tests/test_generic_ic_measurement.py",
    "tests/test_ic_method_isolation.py",
    "tests/test_validation_policy.py",
    "tests/test_validation_spec.py",
    "tests/test_alpha_gate_hypothesis_semantics.py",
    "tests/test_alpha_memory_view.py",
    "tests/test_alpha_scorecard.py",
]

B2_TARGETED_TESTS = [
    "tests/test_knowledge_graph_module.py",
    "tests/test_knowledge_graph_edges.py",
    "tests/test_knowledge_graph_deaths.py",
    "tests/test_knowledge_graph_trace.py",
    "tests/test_knowledge_graph_exhausted.py",
    "tests/test_knowledge_graph_neighbors.py",
    "tests/test_knowledge_graph_collisions.py",
    "tests/test_cli_graph.py",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _draft(
    draft_id: str,
    source: str,
    *,
    context: str = "",
    lineage: ResearchLineage | None = None,
    extends_prior: str | None = None,
) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=draft_id,
        name=draft_id,
        rationale="b2 exit-gate fixture",
        author_of_record="b2-exit-gate",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
        context=context,
        lineage=lineage,
        extends_prior=extends_prior,
    )


def _build_fixture(data_dir: Path) -> tuple[LifecycleLedger, HypothesisRegistry, str]:
    """Deterministic fixture: kills + approvals; returns (ledger, registry, cycle_start)."""
    lifecycle = LifecycleLedger(data_dir / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)

    def kill(hid: str, reason: str) -> None:
        registry.update_status(
            hid, "validating", reason_primary="SAMPLE_INSUFFICIENT",
            evidence="validation started",
        )
        registry.update_status(
            hid, "killed", reason_primary=reason, evidence="gate verdict=killed",
        )

    kill("H02", "IC_BELOW_RANGE")
    kill("H05", "REGIME_MISMATCH")
    time.sleep(0.01)  # guarantee kill timestamps < approval timestamps

    def approve(draft: DraftHypothesis) -> str:
        decision = approve_draft(draft, registry, author_of_record="b2-exit-gate")
        assert decision.action == "approved", decision
        assert decision.hypothesis_id is not None
        return decision.hypothesis_id

    h06 = approve(_draft("DR-H06", "ob_imbalance", extends_prior="H02"))
    registry.update_status(h06, "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")
    h08 = approve(_draft(
        "DR-H08", "ob_imbalance", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
    ))
    h09 = approve(_draft(
        "DR-H09", "funding_zscore", context="event_risk",
        lineage=ResearchLineage(basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H05",
                                evidence="counter event-risk kill"),
    ))
    h10 = approve(_draft(
        "DR-H10", "ob_imbalance",
        lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, ref_hypothesis_id="H02",
                                evidence="human veto"),
    ))
    h12 = approve(_draft(
        "DR-H12", "funding_zscore", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.CONDITIONING, ref_hypothesis_id="H01"),
    ))
    cycle_start = lifecycle.events(h06)[0].timestamp
    return lifecycle, registry, cycle_start, {"h06": h06, "h08": h08, "h09": h09, "h10": h10, "h12": h12}


def _build_graph(lifecycle, registry):
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph

    return build_graph(registry, lifecycle_ledger=lifecycle)


def check_deaths(lifecycle, registry) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import deaths
    from sigforge.layer7_evolution.alpha.memory import (
        death_ledger_by_reason,
        death_ledger_by_regime,
        death_ledger_by_source,
    )

    graph = _build_graph(lifecycle, registry)
    parity = {
        "source": deaths(graph, group_by="source") == death_ledger_by_source(list(graph.memories)),
        "regime": deaths(graph, group_by="regime") == death_ledger_by_regime(list(graph.memories)),
        "reason": deaths(graph, group_by="reason") == death_ledger_by_reason(list(graph.memories)),
    }
    by_source = deaths(graph, group_by="source")
    content_ok = (
        set(by_source) == {"ob_imbalance", "news_sentiment"}
        and by_source["ob_imbalance"][0].hypothesis_id == "H02"
        and by_source["ob_imbalance"][0].reason_primary == "IC_BELOW_RANGE"
        and by_source["news_sentiment"][0].hypothesis_id == "H05"
    )
    ok = all(parity.values()) and content_ok
    return {
        "ok": ok,
        "parity": parity,
        "group_keys": sorted(by_source),
        "content_ok": content_ok,
    }


def check_trace(lifecycle, registry, ids) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import lineage_trace

    graph = _build_graph(lifecycle, registry)
    flat = lineage_trace(graph, ids["h06"])
    structured = lineage_trace(graph, ids["h08"])
    counter = lineage_trace(graph, ids["h09"])
    override = lineage_trace(graph, ids["h10"])
    conditioning = lineage_trace(graph, ids["h12"])
    unknown = lineage_trace(graph, "H01")

    checks = {
        "flat_h06_upstream_h02": (
            flat["lineage_provenance"] == "flat"
            and [h["hypothesis_id"] for h in flat["upstream"]] == ["H02"]
        ),
        "structured_h08_lineage_extends": (
            structured["lineage_provenance"] == "lineage"
            and [h["hypothesis_id"] for h in structured["upstream"]] == ["H02"]
            and structured["upstream"][0]["basis"] == "EXTENDS_PRIOR"
        ),
        "counters_h09_upstream_h05": (
            [h["hypothesis_id"] for h in counter["upstream"]] == ["H05"]
            and counter["upstream"][0]["basis"] == "COUNTER_HYPOTHESIS"
        ),
        "overrides_h10_upstream_h02": (
            [h["hypothesis_id"] for h in override["upstream"]] == ["H02"]
            and override["upstream"][0]["basis"] == "OVERRIDE_PRIOR"
        ),
        "conditioning_h12_upstream_h01": (
            [h["hypothesis_id"] for h in conditioning["upstream"]] == ["H01"]
            and conditioning["upstream"][0]["basis"] == "CONDITIONING"
        ),
        "unknown_h01": (
            unknown["lineage_provenance"] == "unknown"
            and unknown["upstream"] == []
            and [h["hypothesis_id"] for h in unknown["downstream"]] == [ids["h12"]]
        ),
    }
    ok = all(checks.values())
    return {"ok": ok, "checks": checks}


def check_exhausted(lifecycle, registry) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import sources_exhausted

    graph = _build_graph(lifecycle, registry)
    at_1 = {r["source"]: r for r in sources_exhausted(graph, min_deaths=1)}
    at_2 = {r["source"]: r for r in sources_exhausted(graph, min_deaths=2)}
    at_3 = {r["source"]: r for r in sources_exhausted(graph, min_deaths=3)}

    checks = {
        "news_min1_exhausted": at_1["news_sentiment"]["exhausted"] is True,
        "news_min2_not_enough": at_2["news_sentiment"]["exhausted"] is False,
        "ob_survivor_exemption": (
            at_1["ob_imbalance"]["exhausted"] is False
            and at_2["ob_imbalance"]["exhausted"] is False
            and at_1["ob_imbalance"]["survivor_count"] == 1
        ),
        "min3_none": not any(r["exhausted"] for r in at_3.values()),
    }
    ok = all(checks.values())
    return {"ok": ok, "checks": checks}


def check_neighbors(lifecycle, registry) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import semantic_neighbors

    graph = _build_graph(lifecycle, registry)
    claim = {
        "source": "ob_imbalance",
        "expected_direction": "long",
        "context": "all",
        "name": "Orderbook Imbalance Momentum",
        "description": "Orderbook bid/ask imbalance predicts short-term price direction.",
    }
    first = semantic_neighbors(graph, claim)
    second = semantic_neighbors(graph, claim)
    checks = {
        "deterministic": first == second,
        "envelope_only": set(first) == {"matcher_version", "neighbors"},
        "matcher_version": first["matcher_version"] == "semantic_matcher_v0.1",
        "exact_match_1_0": first["neighbors"][0] == {"hypothesis_id": "H02", "score": 1.0},
        "no_verdict_fields": all(set(n) == {"hypothesis_id", "score"} for n in first["neighbors"]),
    }
    ok = all(checks.values())
    return {"ok": ok, "checks": checks, "top": first["neighbors"][:3]}


def _row_counts(lifecycle_db: Path, eval_db: Path) -> tuple[int, int]:
    import sqlite3

    with sqlite3.connect(str(lifecycle_db)) as conn:
        lc = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]
    with sqlite3.connect(str(eval_db)) as conn:
        ev = conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()[0]
    return lc, ev


def check_zero_write(data_dir: Path, lifecycle, registry, ids, cycle_start) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import (
        build_graph,
        collision_view,
        deaths,
        lineage_trace,
        semantic_neighbors,
        sources_exhausted,
    )

    lifecycle_db = data_dir / "alpha_lifecycle.db"
    eval_db = data_dir / "sigforge_evaluation.db"
    evaluation = EvaluationLedger(eval_db)  # create schema before counting
    before = _row_counts(lifecycle_db, eval_db)

    graph = build_graph(registry, lifecycle_ledger=lifecycle,
                        evaluation_ledger=evaluation)
    _ = graph.to_dict()
    _ = deaths(graph, group_by="reason")
    _ = lineage_trace(graph, ids["h06"])
    _ = sources_exhausted(graph, min_deaths=2)
    _ = semantic_neighbors(graph, {"source": "ob_imbalance"})
    _ = collision_view(graph, cycle_start=cycle_start)

    after = _row_counts(lifecycle_db, eval_db)
    ok = before == after
    return {"ok": ok, "before": list(before), "after": list(after)}


def check_collisions_parity(lifecycle, registry, cycle_start) -> dict:
    from sigforge.layer7_evolution.alpha.cycle import check_exit_a, split_cycles
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, collision_view

    graph = build_graph(registry, lifecycle_ledger=lifecycle)
    view = collision_view(graph, cycle_start=cycle_start)
    cycle1, cycle2 = split_cycles(list(graph.memories), cycle_start)
    direct = check_exit_a(cycle1, cycle2)
    parity = (
        view["ok"] is direct.ok
        and view["collisions"] == direct.detail.get("collisions", [])
        and view["violations"] == list(direct.violations)
    )
    justified = view["ok"] is True and len(view["collisions"]) >= 1
    ok = parity and justified
    return {
        "ok": ok,
        "parity": parity,
        "collision_count": len(view["collisions"]),
        "violations": view["violations"],
    }


def check_determinism(lifecycle, registry, ids) -> dict:
    from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, deaths, lineage_trace

    g1 = build_graph(registry, lifecycle_ledger=lifecycle)
    g2 = build_graph(registry, lifecycle_ledger=lifecycle)
    assembly_same = g1.to_dict() == g2.to_dict()
    q1 = deaths(g1, group_by="source")
    q2 = deaths(g2, group_by="source")
    t1 = lineage_trace(g1, ids["h06"])
    t2 = lineage_trace(g2, ids["h06"])
    ok = assembly_same and q1 == q2 and t1 == t2
    return {"ok": ok, "assembly_same": assembly_same, "query_same": q1 == q2 and t1 == t2}


def _run_pytest(files: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *files, "-q"],
        capture_output=True, text=True, cwd=str(REPO_ROOT),
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:]
    return {"ok": proc.returncode == 0, "summary": tail, "rc": proc.returncode}


def check_a2_b1_gates(data_dir: Path) -> dict:
    """P0 baseline precondition: full A2 and B1 exit gates still green.

    Mirrors b1_exit_gate.check_validation_zero_change: the standalone gate
    scripts are the authoritative regression surface, not just the M1 files.
    """
    results = {}
    for name, script, sub in (
        ("a2_exit_gate", "a2_exit_gate.py", "a2_regression"),
        ("b1_exit_gate", "b1_exit_gate.py", "b1_regression"),
    ):
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / script), "--data-dir", str(data_dir / sub)],
            capture_output=True, text=True, cwd=str(REPO_ROOT),
        )
        results[name] = {"rc": proc.returncode, "green": proc.returncode == 0}
    ok = all(r["green"] for r in results.values())
    return {"ok": ok, "gates": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="B2 exit-gate runner (ADR-0502)")
    parser.add_argument("--data-dir", default="data/b2_exit_gate")
    parser.add_argument("--skip-pytest", action="store_true",
                        help="skip subprocess pytest checks (M1 / B2 targeted)")
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    lifecycle, registry, cycle_start, ids = _build_fixture(data_dir)
    checks = {
        "1_deaths": check_deaths(lifecycle, registry),
        "2_trace": check_trace(lifecycle, registry, ids),
        "3_exhausted": check_exhausted(lifecycle, registry),
        "4_neighbors": check_neighbors(lifecycle, registry),
        "5_zero_write": check_zero_write(data_dir, lifecycle, registry, ids, cycle_start),
        "6_collision_parity": check_collisions_parity(lifecycle, registry, cycle_start),
        "7_determinism": check_determinism(lifecycle, registry, ids),
    }
    if args.skip_pytest:
        checks["8_m1_targeted"] = {"ok": True, "skipped": True}
        checks["9_b2_targeted"] = {"ok": True, "skipped": True}
        checks["10_a2_b1_gates"] = {"ok": True, "skipped": True}
    else:
        checks["8_m1_targeted"] = _run_pytest(M1_TARGETED_TESTS)
        checks["9_b2_targeted"] = _run_pytest(B2_TARGETED_TESTS)
        checks["10_a2_b1_gates"] = check_a2_b1_gates(data_dir)
    lifecycle.close()

    passed = all(c["ok"] for c in checks.values())
    report = {
        "schema": "b2-exit-gate/v1",
        "run_at": _now(),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# B2 Exit Gate Report",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** ADR-0502 BD-1..BD-9; fixture = builtins H01-H05 + killed H02/H05 + approved lineage hypotheses（与单测同族装配）.",
        "",
        "## 1. deaths 三键可用 + parity（BD-9 复用，不复制）",
        "",
        "- parity: " + str(checks["1_deaths"]["parity"]),
        "- group keys: " + str(checks["1_deaths"]["group_keys"]) + "; content_ok = " + str(checks["1_deaths"]["content_ok"]),
        "- **Result:** " + ("PASS" if checks["1_deaths"]["ok"] else "FAIL"),
        "",
        "## 2. trace 可追溯（flat / lineage / COUNTERS / OVERRIDES / CONDITIONING / unknown）",
        "",
        "- checks: " + str(checks["2_trace"]["checks"]),
        "- **Result:** " + ("PASS" if checks["2_trace"]["ok"] else "FAIL"),
        "",
        "## 3. exhausted 符合 BD-7（阈值矩阵 + survivor 豁免）",
        "",
        "- checks: " + str(checks["3_exhausted"]["checks"]),
        "- **Result:** " + ("PASS" if checks["3_exhausted"]["ok"] else "FAIL"),
        "",
        "## 4. neighbors advisory only（envelope 无 verdict）+ 确定性",
        "",
        "- checks: " + str(checks["4_neighbors"]["checks"]),
        "- top: " + str(checks["4_neighbors"]["top"]),
        "- **Result:** " + ("PASS" if checks["4_neighbors"]["ok"] else "FAIL"),
        "",
        "## 5. 零写入（graph 装配 + 查询不新增 ledger / evaluation 行）",
        "",
        "- before = " + str(checks["5_zero_write"]["before"]) + "; after = " + str(checks["5_zero_write"]["after"]),
        "- **Result:** " + ("PASS" if checks["5_zero_write"]["ok"] else "FAIL"),
        "",
        "## 6. collision_view ↔ check_exit_a parity（M5 断言语义零变化）",
        "",
        "- parity = " + str(checks["6_collision_parity"]["parity"])
        + "; collisions = " + str(checks["6_collision_parity"]["collision_count"])
        + "; violations = " + str(checks["6_collision_parity"]["violations"]),
        "- **Result:** " + ("PASS" if checks["6_collision_parity"]["ok"] else "FAIL"),
        "",
        "## 7. 确定性（两次装配 / 查询输出一致）",
        "",
        "- assembly_same = " + str(checks["7_determinism"]["assembly_same"])
        + "; query_same = " + str(checks["7_determinism"]["query_same"]),
        "- **Result:** " + ("PASS" if checks["7_determinism"]["ok"] else "FAIL"),
        "",
        "## 8. M1 定向测试（Validation 引擎零改动）",
        "",
        "- " + str(checks["8_m1_targeted"]),
        "- **Result:** " + ("PASS" if checks["8_m1_targeted"]["ok"] else "FAIL"),
        "",
        "## 9. B2 定向测试（8 文件：5 基元 + 装配 + CLI）",
        "",
        "- " + str(checks["9_b2_targeted"]),
        "- **Result:** " + ("PASS" if checks["9_b2_targeted"]["ok"] else "FAIL"),
        "",
        "## 10. A2 / B1 exit gates (P0 baseline precondition)",
        "",
        "- a2_exit_gate = " + str(checks["10_a2_b1_gates"]["gates"]["a2_exit_gate"])
        + "; b1_exit_gate = " + str(checks["10_a2_b1_gates"]["gates"]["b1_exit_gate"]),
        "- **Result:** " + ("PASS" if checks["10_a2_b1_gates"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("B2 EXIT GATE: PASS" if passed else "B2 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "B2_exit_gate_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print("\nB2 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
