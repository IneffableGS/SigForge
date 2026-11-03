"""Validation zero-change baseline snapshot (run BEFORE any B1 change).

Captures the current validation-engine verdict chain on deterministic inputs
(H01 / H02 / H05 from the A2 exit gate) plus the current draft-store
serialization shape, so B1-I12b can prove "Validation zero-change" parity after
B1 lands.

Determinism: IC seeds are FIXED (101 / 202 / 505). The A2 exit gate uses
hash(hypothesis_id) which is randomized per Python process, so the baseline
must NOT reuse that. Window returns reuse a2_exit_gate.RETURNS (module constant).

Usage:
    python scripts/validation_zero_change_baseline.py [--data-dir data/validation_zero_change_baseline]
                                     [--out docs/audit/parity_baseline/b1_validation_baseline.json]
                                     [--report docs/audit/b1_validation_parity_baseline.md]
"""
from __future__ import annotations

import argparse
import hashlib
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

import a2_exit_gate as aeg  # same functions; fixed seeds (not hash())

from sigforge.layer7_evolution.alpha.governance import evaluate_hypothesis_gate
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import ValidationEvidence
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec
from sigforge.layer7_evolution.ledger import EvaluationLedger

SEEDS = {"H01": 101, "H02": 202, "H05": 505}


def _digest(values) -> str:
    return hashlib.sha256(json.dumps(values).encode("utf-8")).hexdigest()[:16]


def capture(registry, hypothesis_id: str, ics, window_returns) -> dict:
    hypothesis = registry.get(hypothesis_id)
    if hypothesis is None:
        raise RuntimeError(f"{hypothesis_id} not registered")
    spec = ValidationSpec(
        hypothesis=hypothesis,
        source_spec=SourceSpec.for_factor(hypothesis.source),
        policy=ValidationPolicy(),
    )
    card = build_scorecard(
        hypothesis_id=hypothesis_id, ics=ics, window_returns=window_returns, is_oos="OOS"
    )
    verdict = evaluate_hypothesis_gate(card, spec)
    evidence = ValidationEvidence.from_validation(
        hypothesis=hypothesis, card=card, verdict=verdict, spec=spec
    )
    return {
        "hypothesis_id": hypothesis_id,
        "expected_direction": hypothesis.expected_direction,
        "effective_regime": hypothesis.effective_regime,
        "falsifiable_ic_range": (
            list(hypothesis.falsifiable_ic_range) if hypothesis.falsifiable_ic_range else None
        ),
        "gate_status": verdict.status,
        "judgment": verdict.judgment,
        "failed_checks": list(verdict.failed_checks),
        "ic_mean": card.ic_mean,
        "ic_ir": card.ic_ir,
        "sample_n": card.sample_n,
        "normalized_ic_mean": evidence.normalized_ic_mean,
        "ic_seed": SEEDS[hypothesis_id],
        "ic_series_hash": _digest(ics),
        "ic_series_head": [round(x, 6) for x in ics[:8]],
        "window_returns_hash": _digest(window_returns),
    }


def draft_serialization_shape() -> dict:
    from sigforge.layer7_evolution.alpha.draft import DraftHypothesis

    d = DraftHypothesis(
        draft_id="SHAPE",
        source="p0_shape_source",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="ic consistently negative for 200+ samples",
        author_of_record="p0-baseline",
        symbol="BTC/USDT",
    )
    keys = sorted(d.to_dict().keys())
    return {
        "to_dict_keys": keys,
        "has_lineage": "lineage" in keys,
        "has_context": "context" in keys,
        "has_review_state": "review_state" in keys,
    }


def draft_store_behavior(tmp: Path) -> dict:
    from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore

    store = DraftStore(str(tmp / "drafts.json"))
    probe = DraftHypothesis(
        draft_id="DR-STORE-PROBE",
        source="s",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="x",
        author_of_record="p0-baseline",
    )
    store.save(probe)
    loaded = store.load("DR-STORE-PROBE")
    removed = store.remove("DR-STORE-PROBE")
    after = store.load("DR-STORE-PROBE")
    return {
        "save_then_load_roundtrip": loaded is not None and loaded.draft_id == probe.draft_id,
        "remove_returns_true": removed is True,
        "remove_then_load_none": after is None,
        "cli_facts": {
            "cmd_alpha_approve_removes": "cli/alpha.py:188 store.remove after approve",
            "cmd_alpha_reject_removes": "cli/alpha.py:208 store.remove after reject",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="B1 P0 validation baseline snapshot")
    parser.add_argument("--data-dir", default="data/validation_zero_change_baseline")
    parser.add_argument("--out", default="docs/audit/parity_baseline/b1_validation_baseline.json")
    parser.add_argument("--report", default="docs/audit/b1_validation_parity_baseline.md")
    args = parser.parse_args()

    data_dir = _safe_reset_data_dir(Path(args.data_dir))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)

    lifecycle = LifecycleLedger(data_dir / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(data_dir / "sigforge_evaluation.db")

    window_returns = list(aeg.RETURNS)
    results = []
    for hid, (expected, _reason, (mean, std)) in aeg.CYCLE1_CASES.items():
        ics = aeg._ics(SEEDS[hid], mean, std, n=250)
        rec = capture(registry, hid, ics, window_returns)
        rec["a2_expected_status"] = expected
        rec["matches_a2_expectation"] = rec["gate_status"] == expected
        results.append(rec)

    policy = ValidationPolicy()
    try:
        policy_defaults = {
            k: (str(v) if not isinstance(v, (int, float, str, bool)) else v)
            for k, v in vars(policy).items()
        }
    except TypeError:
        policy_defaults = {"repr": str(policy)}

    shape = draft_serialization_shape()
    store_beh = draft_store_behavior(data_dir)

    # reproducibility self-check: same inputs -> identical record
    again = capture(
        registry, "H01", aeg._ics(SEEDS["H01"], 0.10, 0.008, n=250), window_returns
    )
    core0 = {k: v for k, v in results[0].items() if k not in ("a2_expected_status", "matches_a2_expectation")}
    reproducible = again == core0
    lifecycle.close()

    baseline = {
        "schema": "b1-validation-baseline/v1",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "harness": "a2_exit_gate functions (ValidationSpec/build_scorecard/evaluate_hypothesis_gate/ValidationEvidence)",
        "seed_note": "fixed IC seeds 101/202/505; a2_exit_gate uses hash() which is process-randomized",
        "cases": results,
        "validation_policy_defaults": policy_defaults,
        "draft_serialization_shape": shape,
        "draft_store_behavior": store_beh,
        "window_returns_hash": _digest(window_returns),
        "reproducible_self_check": reproducible,
    }
    out.write_text(json.dumps(baseline, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

    lines = [
        "# B1 P0 — Validation Zero-Change Baseline",
        "",
        f"> **Captured:** {baseline['captured_at']}（B1 任何代码变更之前）",
        "> **目的:** B1-I12b 的 parity 对账基准——证明 B1 落地后 Validation 引擎判决零变化。",
        f"> **Harness:** {baseline['harness']}；固定 IC 种子 101/202/505（**不沿用 a2_exit_gate 的 hash() 种子**，跨进程随机）。",
        "",
        "## Cases（验证引擎判决）",
        "",
        "| hypothesis | direction | regime | ic_range | gate_status | judgment | ic_mean | ic_ir | normalized_ic_mean | sample_n | failed_checks | a2 期望 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['hypothesis_id']} | {r['expected_direction']} | {r['effective_regime']} | "
            f"{r['falsifiable_ic_range']} | {r['gate_status']} | {r['judgment']} | "
            f"{round(r['ic_mean'], 4) if r['ic_mean'] is not None else '-'} | "
            f"{round(r['ic_ir'], 4) if r['ic_ir'] is not None else '-'} | "
            f"{round(r['normalized_ic_mean'], 4) if r['normalized_ic_mean'] is not None else '-'} | "
            f"{r['sample_n']} | {r['failed_checks'] or '-'} | {r['a2_expected_status']} |"
        )
    lines += [
        "",
        f"**matches_a2_expectation:** {all(r['matches_a2_expectation'] for r in results)}",
        f"**reproducible_self_check:** {reproducible}",
        "",
        "## Draft 序列化形状（当前，供 I2 对账）",
        "",
        f"- `to_dict` keys: {shape['to_dict_keys']}",
        f"- 含 lineage / context / review_state: {shape['has_lineage']} / {shape['has_context']} / {shape['has_review_state']}（B1-I2 落地前必须全为 False）",
        "",
        "## DraftStore 行为（当前）",
        "",
        f"- save→load 往返: {store_beh['save_then_load_roundtrip']}；remove→load 为 None: {store_beh['remove_then_load_none']}",
        f"- CLI 事实: approve 后 `store.remove`（Ledger 已持有证据）；reject 后保留 REJECTED 终端态 + reason（ADR-0501 AD-9，审计轨迹）",
        "",
        "## ValidationPolicy 默认值（M1 参考）",
        "",
    ]
    for k, v in sorted(policy_defaults.items()):
        lines.append(f"- `{k}` = {v}")
    lines += [
        "",
        "## B1 parity 契约",
        "",
        "- I12b 用同一 harness + 同一固定种子对账：判决 / judgment / failed_checks / normalized_ic_mean 逐字段相等。",
        "- I2 落地前，`to_dict` 不含 lineage / context / review_state；落地后 omit-None 保持本基线形状不变。",
    ]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"[B1 P0] cases={len(results)} a2_match={all(r['matches_a2_expectation'] for r in results)} "
          f"reproducible={reproducible}")
    print(f"[B1 P0] out={out}")
    print(f"[B1 P0] report={report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())