"""H-XSEC-4H-CHD-2026-08-R1 — independent final closure verifier.

Does not import the closure runner and does not reuse its in-memory state. It
re-reads the published dataset fingerprint, spec, frozen OOS results, and the
published family/final closure evidence, then independently recomputes family
membership, raw eligibility from the published OOS metrics, the pre-registered
multiplicity accounting, and the deterministic final verdict, and compares
every recorded field. It also verifies that no unregistered adjusted-inference
method was claimed or executed.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = ROOT.parents[3]

DATASET_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"
OOS_EVIDENCE = REPO / "docs" / "audits" / "2026-08-28-h-xsec-chd-oos" / "oos_results.json"
PREREG = REPO / "docs" / "research" / "2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md"
FAMILY_CLOSURE = EVIDENCE_DIR / "family_closure.json"
FINAL_CLOSURE = EVIDENCE_DIR / "final_closure.json"

ACTUAL_FINGERPRINT = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA256 = "1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648"
OOS_COMMIT = "af91931"
PREOOS_COMMIT = "eba791e"
FAMILY = "H-XSEC-4H-CHD-2026-08-R1"
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_show_sha(commit: str, path: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "show", f"{commit}:{path}"],
            cwd=REPO, check=True, capture_output=True,
        )
        return hashlib.sha256(out.stdout).hexdigest()
    except Exception:  # noqa: BLE001 - provenance only
        return None


def git_blob_sha(commit: str, path: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", f"{commit}:{path}"],
            cwd=REPO, check=True, capture_output=True, text=True,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return None


def raw_eligible(oos: dict) -> bool:
    return (
        oos.get("ci_low_bps") is not None
        and oos["ci_low_bps"] >= MIN_NET_CI_LOW_BPS
        and oos.get("sample_count", 0) >= MIN_SAMPLES
        and oos.get("net_edge_bps") is not None
        and oos["net_edge_bps"] > 0
    )


def main() -> int:
    problems: list[str] = []
    checks: dict = {}

    stored_fp = (DATASET_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    manifest = json.loads((DATASET_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stable = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    checks["dataset_fingerprint"] = {
        "stored": stored_fp,
        "rebuilt": rebuilt_fp,
        "expected": ACTUAL_FINGERPRINT,
        "match": stored_fp == rebuilt_fp == ACTUAL_FINGERPRINT,
    }
    if not checks["dataset_fingerprint"]["match"]:
        problems.append("dataset fingerprint mismatch")

    spec_sha = sha256_file(PREREG)
    checks["spec_sha256"] = {"computed": spec_sha, "expected": SPEC_SHA256, "match": spec_sha == SPEC_SHA256}
    if spec_sha != SPEC_SHA256:
        problems.append("spec hash mismatch")

    oos = json.loads(OOS_EVIDENCE.read_text(encoding="utf-8"))
    docs_raw = OOS_EVIDENCE.read_bytes()
    docs_sha = hashlib.sha256(docs_raw.replace(b"\r\n", b"\n")).hexdigest()
    blob_raw = subprocess.run(
        ["git", "show", f"{OOS_COMMIT}:docs/audits/2026-08-28-h-xsec-chd-oos/oos_results.json"],
        cwd=REPO, check=True, capture_output=True,
    ).stdout
    committed_sha = git_blob_sha(OOS_COMMIT, "docs/audits/2026-08-28-h-xsec-chd-oos/oos_results.json")
    checks["oos_results"] = {
        "sha256": docs_sha,
        "commit": OOS_COMMIT,
        "commit_content_match": json.loads(blob_raw) == oos,
        "blob_sha": committed_sha,
        "cells": len(oos.get("cells", [])),
        "dataset_fingerprint": oos.get("dataset_fingerprint"),
        "spec_sha256": oos.get("spec_sha256"),
    }
    if not checks["oos_results"]["commit_content_match"]:
        problems.append("OOS results content does not match frozen OOS commit")
    if oos.get("dataset_fingerprint") != ACTUAL_FINGERPRINT:
        problems.append("OOS results fingerprint mismatch")
    if oos.get("spec_sha256") != SPEC_SHA256:
        problems.append("OOS results spec hash mismatch")
    if len(oos.get("cells", [])) != 9:
        problems.append("OOS results cells != 9")

    expected_ids = [f"{FAMILY}-k{k}-h{h}" for k in (6, 12, 24) for h in (6, 12, 24)]
    cells = oos.get("cells", [])
    ids = [c.get("cell_id") for c in cells]
    checks["family_membership"] = {"expected_ids": expected_ids, "actual_ids": ids, "match": ids == expected_ids}
    if ids != expected_ids:
        problems.append("family membership/order mismatch")

    recomputed: dict[str, bool] = {}
    for cell in cells:
        eligible = raw_eligible(cell.get("oos", {}))
        recomputed[cell["cell_id"]] = eligible
        if cell.get("certification_eligible") != eligible:
            problems.append(f"{cell['cell_id']}: published eligibility != recomputed")
        if "MULTIPLICITY_CORRECTION_REQUIRED" not in (cell.get("certification_reasons") or []):
            problems.append(f"{cell['cell_id']}: missing MULTIPLICITY_CORRECTION_REQUIRED")
    checks["raw_eligibility_recomputed"] = recomputed
    eligible_ids = [cid for cid, ok in recomputed.items() if ok]

    family = json.loads(FAMILY_CLOSURE.read_text(encoding="utf-8"))
    final = json.loads(FINAL_CLOSURE.read_text(encoding="utf-8"))
    checks["family_closure"] = {
        "raw_eligible_ids": family.get("raw_eligible_ids"),
        "adjusted_defined_in_prereg": family.get("adjusted_inference", {}).get("defined_in_prereg"),
        "adjusted_executed": family.get("adjusted_inference", {}).get("executed"),
    }
    checks["final_closure"] = {
        "final_verdict": final.get("final_verdict"),
        "raw_eligible_ids": final.get("raw_eligible_cells"),
        "raw_eligible_count": final.get("raw_eligible_count"),
        "pre_oos_commit": final.get("pre_oos_readiness_commit"),
        "oos_commit": final.get("frozen_oos_commit"),
        "oos_results_sha256": final.get("oos_results_sha256"),
        "verdict": final.get("verdict"),
    }

    if family.get("raw_eligible_ids") != eligible_ids:
        problems.append("family_closure raw eligible ids mismatch")
    if final.get("raw_eligible_cells") != eligible_ids or final.get("raw_eligible_count") != len(eligible_ids):
        problems.append("final_closure raw eligible mismatch")
    expected_final_verdict = "R1_NOT_CERTIFIED_CLOSED" if not eligible_ids else "R1_PENDING_MULTIPLICITY_AND_REPLICATION"
    if final.get("final_verdict") != expected_final_verdict:
        problems.append(f"final verdict mismatch: {final.get('final_verdict')} != {expected_final_verdict}")
    if final.get("pre_oos_readiness_commit") != PREOOS_COMMIT or final.get("frozen_oos_commit") != OOS_COMMIT:
        problems.append("closure commit provenance mismatch")
    if final.get("oos_results_sha256") != docs_sha:
        problems.append("closure oos results sha mismatch")
    if final.get("dataset_fingerprint") != ACTUAL_FINGERPRINT or final.get("spec_sha256") != SPEC_SHA256:
        problems.append("closure fingerprint/spec mismatch")
    if family.get("adjusted_inference", {}).get("executed") is not False:
        problems.append("adjusted inference must not be executed (no pre-registered method)")
    if family.get("adjusted_inference", {}).get("defined_in_prereg") is not False:
        problems.append("adjusted inference must be recorded as not pre-registered")
    if final.get("problems"):
        problems.append("final_closure reports problems")
    if final.get("verdict") != "PASS" or family.get("verdict") != "PASS":
        problems.append("closure evidence verdict not PASS")
    if eligible_ids:
        problems.append("unexpected raw-eligible cells; frozen OOS said NONE")

    report = {
        "harness": str(ROOT.relative_to(REPO)),
        "dataset_fingerprint": stored_fp,
        "spec_sha256": spec_sha,
        "family_membership_checked": len(expected_ids),
        "raw_eligible_recomputed_ids": eligible_ids,
        "final_verdict_recomputed": expected_final_verdict,
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
        "checks": checks,
    }
    (EVIDENCE_DIR / "final_verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
