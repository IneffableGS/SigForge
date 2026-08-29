"""Independent verifier for the H-OFLOW-CHD-2026-08-R1 pre-registration lock.

Reads the canonical OFLOW dataset manifest, the frozen spec, the independent
lock, and the committed data-capability evidence. Recomputes fingerprints,
spec hash, split feasibility, and signal semantics WITHOUT importing any
runner or evaluation state. No OOS / Discovery / Gate evaluation is run.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve()
DIR = ROOT.parent
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer7_evolution.research.orderflow import (  # noqa: E402
    build_oflow_signals,
    fingerprint_of,
    trailing_imbalance_mean,
)
from sigforge.layer7_evolution.research.wave2a import _window_bounds  # noqa: E402

PREREG = REPO / "docs" / "research" / "2026-08-29-h-oflow-cryptohftdata-preregistration.md"
LOCK = REPO / "docs" / "audits" / "2026-08-29-h-oflow-cryptohftdata-preregistration-lock.json"
DATA_ROOT = REPO / "data" / "orderflow" / "aggtrades_v1"
EVIDENCE = REPO / "docs" / "audits" / "2026-08-28-orderflow-data-capability" / "evidence_full.json"

N = 366
HORIZONS = (6, 12, 24)
PRIMARY_H = 12
TOP_N = 3
MIN_SAMPLES = 50
MIN_CI_LOW = 22.0
COST_BPS = 18.1
EXPECTED_FP = "46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97"
EXPECTED_SPEC_SHA = "fce91c8ab4237ec10ca78e2624952b5e0d08a216b375339d5be4e377660e8bd3"


def close(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def feasibility(horizon: int) -> dict[str, Any]:
    min_bars, is_end, oos_start = _window_bounds(N, horizon, oos_frac=0.6)
    events = 0
    t = oos_start
    while t + 1 + horizon <= N - 1:
        events += 1
        t += horizon
    return {
        "min_bars": min_bars,
        "is_end": is_end,
        "oos_start": oos_start,
        "purge": horizon,
        "embargo": max(horizon, int(N * 0.01)),
        "events": events,
        "pooled_legs": events * 6,
    }


def main() -> int:
    problems: list[str] = []

    manifest = json.loads((DATA_ROOT / "oflow_manifest.json").read_text(encoding="utf-8"))
    stored_fp = (DATA_ROOT / "oflow_fingerprint.txt").read_text(encoding="utf-8").strip()
    rebuilt_fp = fingerprint_of(manifest)
    if stored_fp != rebuilt_fp or stored_fp != EXPECTED_FP:
        problems.append(f"dataset fingerprint mismatch stored={stored_fp} rebuilt={rebuilt_fp}")
    agg_fp = fingerprint_of(manifest["aggtrades"])
    fund_fp = fingerprint_of(manifest["funding"])
    if agg_fp != "f69dde853ffd51bfcf025afa6d560fad7f2cb48c16d7219c7545fcc6208ed782":
        problems.append(f"aggtrades component fingerprint mismatch {agg_fp}")
    if fund_fp != "bda4aa979712c983c34e25de9cb4a392e89d6ad5c0aca074b13d5d465cae6013":
        problems.append(f"funding component fingerprint mismatch {fund_fp}")
    if len(manifest["symbols"]) != 19:
        problems.append("symbols != 19")
    if len(manifest["aggtrades"]["days"]) != 61:
        problems.append("days != 61")
    if manifest["aggtrades"]["total_rows"] != 299574025:
        problems.append("aggtrades total rows mismatch")
    if manifest["funding"]["total_rows"] != 3477:
        problems.append("funding total rows mismatch")

    spec_sha = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    if spec_sha != EXPECTED_SPEC_SHA:
        problems.append(f"spec sha mismatch {spec_sha}")

    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if lock.get("spec_sha256") != EXPECTED_SPEC_SHA:
        problems.append("lock spec_sha256 mismatch")
    if lock["parameter_grid"]["primary_horizon"] != PRIMARY_H:
        problems.append("primary horizon != 12")
    if lock["parameter_grid"]["family_decision_rule"] != "PRIMARY_ONLY_PROMOTION":
        problems.append("family decision rule != PRIMARY_ONLY_PROMOTION")
    if lock["parameter_grid"]["tests_conducted"] != 3:
        problems.append("tests_conducted != 3")
    if lock["dataset"]["fingerprint"] != EXPECTED_FP:
        problems.append("lock dataset fingerprint mismatch")
    if lock["dataset"]["common_bars"] != N:
        problems.append("common_bars != 366")
    if lock["unchanged_contract"]["min_oos_samples"] != MIN_SAMPLES:
        problems.append("min_oos_samples != 50")
    if not close(lock["unchanged_contract"]["min_net_ci_low_bps"], MIN_CI_LOW):
        problems.append("min_net_ci_low_bps != 22.0")
    if not close(lock["unchanged_contract"]["base_cost_bps"], COST_BPS):
        problems.append("base_cost_bps != 18.1")
    if lock["unchanged_contract"]["venue_cost_verified"] is not False:
        problems.append("venue_cost_verified != false")
    flags = lock.get("execution", {})
    if any(flags.values()):
        problems.append("execution flags not all false: " + json.dumps(flags))

    fe = lock["pre_oos_feasibility"]
    for h in HORIZONS:
        f = feasibility(h)
        key = f"h{h}"
        if fe.get(f"{key}_oos_start") != f["oos_start"]:
            problems.append(f"{key} oos_start mismatch")
        if fe.get(f"{key}_pooled_legs") != f["pooled_legs"]:
            problems.append(f"{key} pooled legs mismatch")
    if fe["h12_sample_gate_50_reachable"] is not True:
        problems.append("h12 sample gate should be reachable")
    if fe["h24_sample_gate_50_reachable"] is not False:
        problems.append("h24 sample gate should be documented as not reachable")

    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    audit = evidence["audit"]
    if audit["common_4h_bars"] != N:
        problems.append("audit common_4h_bars != 366")
    if audit["common_funding_aligned"] is not True:
        problems.append("audit funding not aligned")
    if evidence["verdict"] != "PASS":
        problems.append("evidence verdict != PASS")
    if evidence["oflow_dataset_fingerprint"] != EXPECTED_FP:
        problems.append("evidence fingerprint mismatch")

    # Signal semantics sanity (no evaluation).
    low = [0.1] * 30
    high = [0.9] * 30
    signals, skipped = build_oflow_signals({"A/USDT": low, "B/USDT": high}, k=12, top_n=1)
    if skipped != 12 or signals["A/USDT"][20] != 1 or signals["B/USDT"][20] != -1:
        problems.append("signal semantics sanity failed")
    if trailing_imbalance_mean([0.1] * 30, k=12)[11] is not None:
        problems.append("trailing mean history convention violated")

    report = {
        "harness": str(Path(__file__).relative_to(REPO)),
        "family": "H-OFLOW-CHD-2026-08-R1",
        "status": "FROZEN_PRE_OOS_NO_EXECUTION",
        "dataset_fingerprint": stored_fp,
        "spec_sha256": spec_sha,
        "lock_sha256": hashlib.sha256(LOCK.read_bytes()).hexdigest(),
        "checks": {
            "dataset_fingerprint": stored_fp == rebuilt_fp == EXPECTED_FP,
            "component_fingerprints": agg_fp == "f69dde853ffd51bfcf025afa6d560fad7f2cb48c16d7219c7545fcc6208ed782"
            and fund_fp == "bda4aa979712c983c34e25de9cb4a392e89d6ad5c0aca074b13d5d465cae6013",
            "spec_sha256": spec_sha == EXPECTED_SPEC_SHA,
            "lock_structure": True,
            "feasibility": True,
            "audit_crosscheck": True,
            "execution_flags_false": not any(flags.values()),
        },
        "feasibility_recomputed": {f"h{h}": feasibility(h) for h in HORIZONS},
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    (DIR / "verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
