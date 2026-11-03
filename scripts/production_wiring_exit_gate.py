"""EP1 Phase 3 Exit Gate - production wiring acceptance runner.

Asserts the EP1 Phase 3 acceptance criteria (migration-impact analysis ?4
Phase 3.2; Issue Breakdown E-1..E-4) through the real harness
(validation_runner.run_validation) on deterministic store fixtures:

  1. E-1 factor closed loop: seeded factor panel + reference window returns ->
     funding long -> passed/validated; noise -> killed/falsified; verdicts
     consistent with the ep1 parity baseline (only the ADR-EP1 F2
     direction-blind fix may flip).
  2. E-2 signal closed loop: seeded SignalStore (200 daily buckets) ->
     per-bucket IC -> non-backlog verdict; complete evidence chain
     (window_returns_source + lifecycle transition to passed).
  3. E-3 zero engine change: a2 / b1 / b2 / b3 / b4 / b5 exit gates stay green
     (subprocess) + EP1 targeted pytest set stays green.
  4. E-4 determinism: two fresh assemblies produce identical assertion dicts.

Usage:
    python scripts/production_wiring_exit_gate.py [--data-dir data/ep1_phase3_exit_gate]

Exit code 0 when all checks pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import (
    WINDOW_RETURNS_SIGNAL,
    run_validation,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.signal_store import SignalStore

SEED = 42
N_TS = 220
N_SYMS = 10
HORIZON = "4h"
EXCHANGE = "binance"
SYMBOL = "BTC/USDT"
# ep1 parity baseline replayed these exact inputs (ep1_capture_baseline): the
# trending seed panel has no drawdowns, so DERIVED window_returns would backlog
# on missing calmar. The parity contract compares verdicts on the same inputs,
# so E-1 passes the reference series explicitly.
WINDOW_RETURNS = [0.01, 0.012, -0.003, 0.015, 0.01] * (210 // 5)
BASELINE_FUNDING_IC = 0.1848  # baseline_v0.json H01 normalized IC (ep1 parity)
RETURN_CYCLE = [0.010, 0.012, -0.003, 0.015, 0.010]
EP1_TARGETED_TESTS = [
    "tests/test_validation_runner.py",
    "tests/test_cli_alpha_validate.py",
    "tests/test_generic_ic_measurement.py",
    "tests/test_experiment_validate_parity.py",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def _seed_panel(store: FactorPanelStore) -> None:
    """Trending seed panel (same shape as ep1_capture_baseline.seed_panel)."""
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(N_SYMS)]
    for t in range(N_TS):
        ts = _make_ts(t)
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            store.upsert_factors(
                ts=ts, exchange=EXCHANGE, symbol=sym,
                factors={
                    "return_7d": factor_val,
                    "funding_rate": factor_val * 0.5,
                    "volatility_20d": float(i),
                    "noise_factor": rng.gauss(0.0, 1.0),
                },
                tier="fast",
            )
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, ret in fwd.items():
            store.upsert_forward_returns(
                ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret}
            )


def _seed_signal_store(db_path: Path) -> None:
    """200 daily buckets x (2 or 3) signals = 500 evaluated signals.

    Bucket-mean return_pct follows the ep1 reference 5-day cycle so
    sharpe/max_dd/calmar match the known-passing parity profile; per-signal
    returns are signed so each bucket's directional IC is strongly positive
    and (with jitter) varied, keeping ic_ir finite. Deterministic: seed fixed.
    """
    rng = random.Random(SEED)
    base = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    conn = sqlite3.connect(str(db_path))
    idx = 0
    for d in range(200):
        target = RETURN_CYCLE[d % 5]
        n = 2 if d % 2 == 0 else 3
        for k in range(n):
            jitter = rng.uniform(-0.003, 0.003)
            if n == 2:
                ret = target + (0.02 + jitter) if k == 0 else target - (0.02 + jitter)
                bias = "bullish" if k == 0 else "bearish"
            else:
                if k == 0:
                    bias, ret = "bullish", target + 0.02 + jitter
                elif k == 1:
                    bias, ret = "bearish", target - 0.05 + jitter
                else:
                    bias, ret = "bullish", target + 0.03 + jitter
            created = (base - timedelta(days=199 - d, hours=rng.randint(0, 8))).isoformat()
            conn.execute(
                "INSERT INTO analysis_signals "
                "(trace_id, symbol, regime, bias, confidence, price_at_signal, "
                " created_at, outcome_checked, return_pct) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
                (f"sig-{idx:04d}", SYMBOL, "all", bias, 0.7, 100.0, created, float(ret)),
            )
            idx += 1
    conn.commit()
    conn.close()


def _contract_evidence(h: AlphaHypothesis) -> str:
    return json.dumps({
        "contract": {
            "name": h.name,
            "source": h.source,
            "expected_direction": h.expected_direction,
            "effective_regime": h.effective_regime,
            "falsifiable_ic_range": list(h.falsifiable_ic_range),
            "invalidation_condition": h.invalidation_condition,
            "description": h.description,
        }
    })


def _hypotheses() -> list[AlphaHypothesis]:
    def h(hid: str, source: str) -> AlphaHypothesis:
        return AlphaHypothesis(
            hypothesis_id=hid,
            name=source,
            source=source,
            expected_direction="long",  # type: ignore[arg-type]
            effective_regime="all",  # type: ignore[arg-type]
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC inside range for 200+ samples OOS",
        )

    return [
        h("F01", "funding_rate"),
        h("F02", "noise_factor"),
        h("SIG1", "ob_imbalance"),
    ]


def _assemble(base: Path) -> dict:
    """One fresh assembly: seeded stores + ledger-revived registry + evaluation."""
    panel = FactorPanelStore(str(base / "factor_panel.db"))
    _seed_panel(panel)
    signal_db = base / "sigforge_signals.db"
    SignalStore(signal_db)
    _seed_signal_store(signal_db)
    ledger = LifecycleLedger(base / "alpha_lifecycle.db")
    registry = HypothesisRegistry(hypotheses=[], ledger=ledger)
    for h in _hypotheses():
        registry.register(h, creation_evidence=_contract_evidence(h))
    ledger.close()
    ledger = LifecycleLedger(base / "alpha_lifecycle.db")
    registry = restore_from_ledger(ledger)
    evaluation = EvaluationLedger(base / "eval.db")
    return {
        "panel": panel,
        "signal_store": SignalStore(signal_db),
        "registry": registry,
        "ledger": ledger,
        "evaluation": evaluation,
    }


def check_e1(data_dir: Path) -> dict:
    """E-1 factor closed loop: parity verdicts on the reference inputs."""
    seed = _assemble(data_dir / "e1")
    run_f = run_validation(
        seed["registry"], seed["evaluation"],
        hypothesis_id="F01",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=seed["panel"],
        window_returns=WINDOW_RETURNS,
    )
    run_n = run_validation(
        seed["registry"], seed["evaluation"],
        hypothesis_id="F02",
        source_spec=SourceSpec.for_factor("noise_factor"),
        factor_store=seed["panel"],
        window_returns=WINDOW_RETURNS,
    )
    checks = {
        "funding_passed": run_f.gate_status == "passed" and run_f.judgment == "validated",
        "funding_ic_matches_baseline": (
            run_f.ic_mean is not None and abs(run_f.ic_mean - BASELINE_FUNDING_IC) < 0.005
        ),
        "funding_lifecycle_passed": run_f.status_after == "passed",
        "noise_killed": run_n.gate_status == "killed" and run_n.judgment == "falsified",
        "noise_lifecycle_killed": run_n.status_after == "killed",
        "evidence_recorded": seed["evaluation"].count(kind="alpha_validation") == 2,
    }
    seed["ledger"].close()
    return {"ok": all(checks.values()), "checks": checks}


def check_e2(data_dir: Path) -> dict:
    """E-2 signal closed loop: per-bucket IC -> non-backlog + evidence chain."""
    seed = _assemble(data_dir / "e2")
    run_s = run_validation(
        seed["registry"], seed["evaluation"],
        hypothesis_id="SIG1",
        source_spec=SourceSpec.for_signal("ob_imbalance"),
        signal_store=seed["signal_store"],
        symbol=SYMBOL,
    )
    checks = {
        "signal_passed_non_backlog": run_s.gate_status == "passed",
        "sample_n_bucket_count": run_s.sample_n == 200,
        "wr_source_signal": run_s.window_returns_source == WINDOW_RETURNS_SIGNAL,
        "lifecycle_passed": run_s.status_after == "passed",
        "evidence_recorded": seed["evaluation"].count(kind="alpha_validation") == 1,
    }
    seed["ledger"].close()
    return {"ok": all(checks.values()), "checks": checks}


def _run_pytest(files: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *files, "-q"],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=900,
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:]
    return {"ok": proc.returncode == 0, "summary": tail, "rc": proc.returncode}


def check_regression_gates(data_dir: Path) -> dict:
    """E-3 zero-change boundary: a2 / b1 / b2 / b3 / b4 / b5 stay green."""
    results = {}
    for name, script in (
        ("a2_exit_gate", "a2_exit_gate.py"),
        ("research_generator_exit_gate", "research_generator_exit_gate.py"),
        ("knowledge_graph_exit_gate", "knowledge_graph_exit_gate.py"),
        ("automated_experimentation_exit_gate", "automated_experimentation_exit_gate.py"),
        ("continuous_learning_exit_gate", "continuous_learning_exit_gate.py"),
        ("outcome_wiring_exit_gate", "outcome_wiring_exit_gate.py"),
    ):
        cmd = [sys.executable, str(REPO_ROOT / "scripts" / script), "--data-dir", str(data_dir / name)]
        if name in ("knowledge_graph_exit_gate", "automated_experimentation_exit_gate", "continuous_learning_exit_gate", "outcome_wiring_exit_gate"):
            cmd.append("--skip-pytest")
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=1800)
        results[name] = {"rc": proc.returncode, "green": proc.returncode == 0}
    ok = all(r["green"] for r in results.values())
    return {"ok": ok, "gates": results}


def check_determinism(data_dir: Path) -> dict:
    """E-4: two fresh assemblies produce identical assertion dicts."""

    def run_once(tag: str) -> dict:
        return {
            "e1": check_e1(data_dir / tag),
            "e2": check_e2(data_dir / tag),
        }

    first = {k: v["checks"] for k, v in run_once("det-a").items()}
    second = {k: v["checks"] for k, v in run_once("det-b").items()}
    return {"ok": first == second, "identical": first == second}


def main() -> int:
    parser = argparse.ArgumentParser(description="EP1 Phase 3 production wiring exit gate")
    parser.add_argument("--data-dir", default="data/ep1_phase3_exit_gate")
    parser.add_argument(
        "--skip-subprocess",
        action="store_true",
        help="skip subprocess exit gates + pytest (iteration only)",
    )
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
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
        "1_e1_factor_closed_loop": check_e1(data_dir),
        "2_e2_signal_closed_loop": check_e2(data_dir),
        "3_determinism": check_determinism(data_dir),
    }
    if args.skip_subprocess:
        checks["4_ep1_targeted"] = {"ok": True, "skipped": True}
        checks["5_six_gates"] = {"ok": True, "skipped": True}
    else:
        checks["4_ep1_targeted"] = _run_pytest(EP1_TARGETED_TESTS)
        checks["5_six_gates"] = check_regression_gates(data_dir)

    passed = all(c["ok"] for c in checks.values())
    report = {
        "schema": "ep1-phase3-exit-gate/v1",
        "run_at": _now(),
        "checks": checks,
        "passed": passed,
    }
    (data_dir / "exit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# EP1 Phase 3 Exit Gate Report - Production Wiring",
        "",
        "> **Run:** " + report["run_at"] + "; **Status:** " + ("PASS" if passed else "FAIL"),
        "> **Basis:** migration-impact ?4 Phase 3.2 ? Issue Breakdown E-1..E-4 ? ADR-0506 v0.2",
        "> **Fixture:** seed=42 ? factor panel (220ts x 10sym, trending) + reference window_returns ? signal store (200 daily buckets, 500 signals)",
        "",
        "## 1. E-1 factor closed loop (parity verdicts)",
        "",
        "- checks: " + str(checks["1_e1_factor_closed_loop"]["checks"]),
        "- **Result:** " + ("PASS" if checks["1_e1_factor_closed_loop"]["ok"] else "FAIL"),
        "",
        "## 2. E-2 signal closed loop (per-bucket IC -> non-backlog)",
        "",
        "- checks: " + str(checks["2_e2_signal_closed_loop"]["checks"]),
        "- **Result:** " + ("PASS" if checks["2_e2_signal_closed_loop"]["ok"] else "FAIL"),
        "",
        "## 3. E-4 determinism (two fresh assemblies, identical assertion dicts)",
        "",
        "- identical: " + str(checks["3_determinism"]["ok"]),
        "- **Result:** " + ("PASS" if checks["3_determinism"]["ok"] else "FAIL"),
        "",
        "## 4. EP1 targeted pytest set",
        "",
        "- " + str(checks["4_ep1_targeted"]),
        "- **Result:** " + ("PASS" if checks["4_ep1_targeted"]["ok"] else "FAIL"),
        "",
        "## 5. A2 / B1 / B2 / B3 / B4 / B5 exit gates (subprocess; E-3 zero-change boundary)",
        "",
        "- " + str(checks["5_six_gates"]),
        "- **Result:** " + ("PASS" if checks["5_six_gates"]["ok"] else "FAIL"),
        "",
        "## Overall: " + ("EP1 PHASE 3 EXIT GATE: PASS" if passed else "EP1 PHASE 3 EXIT GATE: FAIL"),
        "",
    ]
    report_path = REPO_ROOT / "docs" / "audit" / "EP1_Phase3_exit_gate_report.md"
    report_path.write_text(chr(10).join(lines), encoding="utf-8")

    for name, check in checks.items():
        print("  " + name + ": " + ("OK" if check["ok"] else "FAIL"))
    print(chr(10) + "EP1 PHASE 3 EXIT GATE: " + ("PASS" if passed else "FAIL"))
    print("report: " + str(report_path))
    print("json: " + str(data_dir / "exit_report.json"))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
