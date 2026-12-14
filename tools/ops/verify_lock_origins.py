"""Offline historic lock provenance & compatibility verifier.

Preserves all immutable historic locks untouched. Reports git-origin byte matches,
current worktree drift, and additive-only AST compatibility for withdrawn units.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.application.lock_provenance import (  # noqa: E402
    HISTORIC_LOCK_ORIGINS,
    canonical_sha256,
    verify_historic_lock_compatibility,
)

ORIGINS = {
    "h-lowvol-1w-preregistration": "e6bb89a4262eba73cc7d837234a227d9c3893c03",
    "holdout-batch-1-preregistration": "730751a9b19d9fcff61c27edf4ba9d52aa6bffaa",
    "holdout-batch-2-preregistration": "e4066512a6fb44cc3cc626871d59f75a6dc4bc9e",
    "unit-amendment": "ce3ec9643e784f0cf67151474c54c00f4d68f353",
}


def fingerprint(raw: bytes) -> str:
    return canonical_sha256(raw)


def compare(label: str, rev: str) -> dict:
    path = f"docs/audits/2026-11-04-{label}-lock.json"
    verdict = verify_historic_lock_compatibility(
        ROOT / path,
        root=ROOT,
        origins=HISTORIC_LOCK_ORIGINS,
    )
    if verdict["status"] in ("LOCK_MISSING", "LOCK_TAMPERED", "ORIGIN_MISMATCH"):
        raise ValueError(f"{verdict['status']}: {path}: {verdict['blocking_mismatches']}")
    return {
        "lock": path,
        "revision": rev,
        "original_matches": verdict["origin_matches"],
        "worktree_drift": verdict["worktree_drift"],
        "additive_compatible": verdict["additive_compatible"],
        "status": verdict["status"],
        "compatible_with_withdrawn_contract": verdict["ok"],
    }


if __name__ == "__main__":
    print(json.dumps([compare(*item) for item in ORIGINS.items()], indent=2))
