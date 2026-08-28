"""H-XSEC-4H-CHD-2026-08-R1 — Statistical / Family Closure runner (fail-closed).

Inputs are ONLY the already-published and verified artifacts:
- canonical dataset data/cryptohftdata_long_window_s3 (fingerprint check only)
- frozen spec docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md
- frozen OOS results docs/audits/2026-08-28-h-xsec-chd-oos/oos_results.json
  (commit af91931) and the dataset-root research copy

It does NOT re-execute OOS, does NOT search parameters, does NOT drop cells,
and does NOT invent a multiplicity-correction method.

Audited pre-registered multiplicity semantics (evidence-first):
- CHD prereg section 7/9 and prereg lock: tests_conducted=9,
  MULTIPLICITY_CORRECTION_REQUIRED on every cell; eligible cells are only
  CERTIFICATION_ELIGIBLE and still require multiplicity correction + human
  replication; nothing auto-certifies.
- No adjusted-inference procedure (no method name, no alpha level, no
  family-wise/FDR rule) is defined in the prereg, prereg lock, governance.py,
  validation.py, or any existing evidence.
- The project's established multiplicity review (2026-08-27) states
  "family-level statistical evidence is not established until multiplicity
  correction / adjusted evidence exists".

Therefore this runner records the pre-registered accounting semantics and
derives the deterministic final verdict from the frozen raw gate alone
(0/9 cells raw-eligible), and explicitly marks family-level ADJUSTED inference
as NOT DEFINED / NOT EXECUTED instead of fabricating one.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = ROOT.parents[3]

DATASET_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"
OOS_EVIDENCE = REPO / "docs" / "audits" / "2026-08-28-h-xsec-chd-oos" / "oos_results.json"
OOS_DATASET_COPY = DATASET_ROOT / "research" / "h_xsec_chd_2026_08_r1_results.json"
PREREG = REPO / "docs" / "research" / "2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md"
LOCK = REPO / "docs" / "audits" / "2026-08-27-h-xsec-cryptohftdata-preregistration-lock.json"

ACTUAL_FINGERPRINT = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA256 = "1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648"
OOS_COMMIT = "af91931"
PREOOS_COMMIT = "eba791e"
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0
FAMILY = "H-XSEC-4H-CHD-2026-08-R1"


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

    # --- canonical dataset fingerprint (actual repo value, not guessed) ---
    stored_fp = (DATASET_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    manifest = json.loads((DATASET_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stable = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    if stored_fp != rebuilt_fp or stored_fp != ACTUAL_FINGERPRINT:
        problems.append(f"fingerprint mismatch: stored={stored_fp} rebuilt={rebuilt_fp} expected={ACTUAL_FINGERPRINT}")

    # --- spec hash ---
    spec_sha = sha256_file(PREREG)
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if spec_sha != SPEC_SHA256 or lock.get("spec_sha256") != SPEC_SHA256:
        problems.append(f"spec hash mismatch: {spec_sha}")

    # --- frozen OOS results (committed evidence + dataset-root copy must match) ---
    oos_docs = json.loads(OOS_EVIDENCE.read_text(encoding="utf-8"))
    oos_dataset = json.loads(OOS_DATASET_COPY.read_text(encoding="utf-8"))
    docs_raw = OOS_EVIDENCE.read_bytes()
    docs_sha = hashlib.sha256(docs_raw.replace(b"\r\n", b"\n")).hexdigest()
    blob_raw = subprocess.run(
        ["git", "show", f"{OOS_COMMIT}:docs/audits/2026-08-28-h-xsec-chd-oos/oos_results.json"],
        cwd=REPO, check=True, capture_output=True,
    ).stdout
    committed_sha = git_blob_sha(OOS_COMMIT, "docs/audits/2026-08-28-h-xsec-chd-oos/oos_results.json")
    if oos_docs != oos_dataset:
        problems.append("OOS results differ between docs evidence and dataset research copy")
    if json.loads(blob_raw) != oos_docs:
        problems.append(f"OOS results content not identical to commit {OOS_COMMIT}")
    if committed_sha is None:
        problems.append("OOS results blob sha unavailable")
    if oos_docs.get("dataset_fingerprint") != ACTUAL_FINGERPRINT:
        problems.append("OOS results dataset_fingerprint mismatch")
    if oos_docs.get("spec_sha256") != SPEC_SHA256:
        problems.append("OOS results spec_sha256 mismatch")
    cells = oos_docs.get("cells", [])
    if len(cells) != 9:
        problems.append(f"expected 9 cells, got {len(cells)}")

    expected_ids = [
        f"{FAMILY}-k{k}-h{h}" for k in (6, 12, 24) for h in (6, 12, 24)
    ]
    if [c.get("cell_id") for c in cells] != expected_ids:
        problems.append("cell ids do not match the frozen 9-cell family grid order")

    # --- raw eligibility recomputed from published OOS metrics (no OOS re-run) ---
    per_cell: list[dict] = []
    eligible_ids: list[str] = []
    for cell in cells:
        oos = cell.get("oos", {})
        eligible = raw_eligible(oos)
        if eligible:
            eligible_ids.append(cell["cell_id"])
        per_cell.append(
            {
                "cell_id": cell.get("cell_id"),
                "k": cell.get("k"),
                "horizon": cell.get("holding_horizon"),
                "status": cell.get("status"),
                "certification_eligible_published": bool(cell.get("certification_eligible")),
                "certification_eligible_recomputed": eligible,
                "sample_count": oos.get("sample_count"),
                "net_edge_bps": oos.get("net_edge_bps"),
                "ci_low_bps": oos.get("ci_low_bps"),
                "reasons": cell.get("certification_reasons"),
            }
        )
        if cell.get("certification_eligible") != eligible:
            problems.append(f"{cell.get('cell_id')}: published eligibility != recomputed")

    # --- pre-registered multiplicity semantics (recording only; no method) ---
    multiplicity = {
        "tests_conducted": 9,
        "family_primary": FAMILY,
        "correction_required": True,
        "pre_registered_correction_method": None,
        "adjusted_inference_executed": False,
        "adjusted_inference_reason": (
            "No multiplicity-correction method (no method name, no alpha level, no "
            "family-wise/FDR procedure) is defined in the prereg, prereg lock, "
            "governance.py, validation.py, or existing evidence. Per project "
            "multiplicity-review semantics, family-level adjusted evidence is "
            "NOT ESTABLISHED; this runner does not invent a method."
        ),
        "every_cell_marked": all(
            "MULTIPLICITY_CORRECTION_REQUIRED" in (c.get("certification_reasons") or [])
            for c in cells
        ),
    }

    final_verdict = "R1_NOT_CERTIFIED_CLOSED" if not eligible_ids else "R1_PENDING_MULTIPLICITY_AND_REPLICATION"
    final_closure = {
        "family": FAMILY,
        "dataset_fingerprint": stored_fp,
        "spec_sha256": spec_sha,
        "pre_oos_readiness_commit": PREOOS_COMMIT,
        "frozen_oos_commit": OOS_COMMIT,
        "oos_results_sha256": docs_sha,
        "oos_results_blob_sha": committed_sha,
        "family_membership_cells": len(cells),
        "raw_eligible_cells": eligible_ids,
        "raw_eligible_count": len(eligible_ids),
        "certification_eligible_published": oos_docs.get("certification_eligible_cells"),
        "final_verdict": final_verdict,
        "statement": (
            "No cell of the 9-cell family satisfies the frozen certification "
            "semantics (raw eligibility = 0/9). Therefore R1 is NOT CERTIFIED "
            "and CLOSED. No cell is described as Alpha or Candidate; this is not "
            "an assertion that alpha does not exist."
        ),
        "multiplicity": multiplicity,
        "per_cell": per_cell,
        "problems": problems,
        "verdict": "PASS" if not problems else "FAIL",
    }

    family_closure = {
        "kind": "r1_statistical_family_closure",
        "input": {
            "dataset_root": str(DATASET_ROOT.relative_to(REPO)),
            "dataset_fingerprint": stored_fp,
            "spec": str(PREREG.relative_to(REPO)),
            "spec_sha256": spec_sha,
            "oos_results": str(OOS_EVIDENCE.relative_to(REPO)),
            "oos_results_sha256": docs_sha,
            "oos_commit": OOS_COMMIT,
            "note": "no OOS re-execution; published frozen results only",
        },
        "family": FAMILY,
        "tests_conducted": 9,
        "raw_eligible_count": len(eligible_ids),
        "raw_eligible_ids": eligible_ids,
        "adjusted_inference": {
            "defined_in_prereg": False,
            "method": None,
            "executed": False,
            "reason": multiplicity["adjusted_inference_reason"],
        },
        "per_cell": per_cell,
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    (EVIDENCE_DIR / "family_closure.json").write_text(
        json.dumps(family_closure, indent=2, sort_keys=True), encoding="utf-8"
    )
    (EVIDENCE_DIR / "final_closure.json").write_text(
        json.dumps(final_closure, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(final_closure, indent=2, sort_keys=True))
    return 0 if final_closure["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
