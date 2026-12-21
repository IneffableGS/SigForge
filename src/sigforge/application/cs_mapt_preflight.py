"""Read-only preflight for the registered CS-MAPT paired proposal."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.application.research_records import spec_sha256

REPO_ROOT = Path(__file__).resolve().parents[3]

_PROPOSAL = "config/research/cs_mapt_first_pair.json"
_SPEC_SHA = "7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40"


def _digest(path: Path, *, lf: bool) -> str:
    if lf:
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check_registered_pair(root: Path = REPO_ROOT, *, data_root: Path | None = None) -> dict:
    """No queue, write, market series, labels, or path supplied by the browser."""
    draft = json.loads((root / _PROPOSAL).read_bytes())
    fingerprint = spec_sha256(draft)
    if fingerprint != _SPEC_SHA:
        raise ValueError("PAIR_PROPOSAL_FINGERPRINT_MISMATCH")
    refs = draft["bindings"]
    inputs = dict(refs["components_lf_sha256"])
    for role in ("parent", "summary", "matrix"):
        inputs[refs[f"{role}_file"]] = refs[f"{role}_sha256"]

    def check_files(base: Path, manifest: dict, *, lf: bool) -> dict:
        checks = {}
        base = base.resolve(strict=True)
        for name, expected in manifest.items():
            path = (base / name).resolve()
            if not path.is_relative_to(base):
                checks[name] = "OUTSIDE_ROOT"
            elif not path.is_file():
                checks[name] = "MISSING"
            else:
                checks[name] = "MATCH" if _digest(path, lf=lf) == expected else "CHANGED"
        return checks

    repo_files = check_files(root, inputs, lf=True)
    artifacts = check_files(data_root, refs["artifacts"], lf=False) if data_root is not None else None
    return {
        "experiment_id": draft["experiment_id"],
        "revision": draft["revision"],
        "spec_sha256": fingerprint,
        "status": "BLOCKED_PROPOSAL_ONLY",
        "approval": draft["approval"],
        "run_status": "NOT_RUN",
        "configuration_ids": draft["budget"]["plan"],
        "risk_configurations": draft["budget"]["risk_configurations"],
        "trials_consumed": draft["budget"]["consumed"],
        "unbound": sorted(k for k, v in draft["missing_bindings"].items() if v is None),
        "repo_files": repo_files,
        "artifact_status": "NOT_CHECKED" if artifacts is None else
                           "MATCH" if all(v == "MATCH" for v in artifacts.values()) else "BLOCKED",
        "artifact_checks": artifacts,
        "execution_authorized": False,
    }
