"""Historic preregistration lock provenance and AST-exact compatibility verification.

Preserves immutable historic locks and original failure/withdrawal records without ever
mutating lock hashes or lowering gates. A historic lock whose units are all formally
withdrawn may pass compatibility verification ONLY when:
  1. The lock file itself matches its pinned git origin revision byte-for-byte.
  2. Every locked file matches its expected SHA-256 at that pinned git origin revision.
  3. Any file that drifted in the current checkout is strictly additive-only Python
     whose original top-level functions, classes, and module-level constants have
     identical normalized ASTs to the pinned origin revision.

Any tampered lock, wrong origin revision, missing git provenance, modified original
symbol, or drift on an active (non-withdrawn) unit fails closed.
"""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HistoricLockOrigin:
    lock_relpath: str
    origin_revision: str
    lock_sha256: str
    withdrawn_units: tuple[str, ...]
    withdrawal_reference: str | None = None
    additive_compatible_paths: tuple[str, ...] = ()


# Immutable origin bindings verified against repository git history.
# Never modify the historic lock files themselves.
HISTORIC_LOCK_ORIGINS: dict[str, HistoricLockOrigin] = {
    "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json": HistoricLockOrigin(
        lock_relpath="docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
        origin_revision="e6bb89a4262eba73cc7d837234a227d9c3893c03",
        lock_sha256="687928209f5e6f80b4d11579a0bf44444a2dc266e8cc096da033d0855f39f4df",
        withdrawn_units=("H-LOWVOL-1W",),
        withdrawal_reference="UNIT-WITHDRAWAL-2026-12-03",
        additive_compatible_paths=("src/sigforge/contracts/risk_metrics.py",),
    ),
    "docs/audits/2026-11-04-holdout-batch-1-preregistration-lock.json": HistoricLockOrigin(
        lock_relpath="docs/audits/2026-11-04-holdout-batch-1-preregistration-lock.json",
        origin_revision="730751a9b19d9fcff61c27edf4ba9d52aa6bffaa",
        lock_sha256="",
        withdrawn_units=(),
        withdrawal_reference=None,
        additive_compatible_paths=("src/sigforge/contracts/risk_metrics.py",),
    ),
    "docs/audits/2026-11-04-holdout-batch-2-preregistration-lock.json": HistoricLockOrigin(
        lock_relpath="docs/audits/2026-11-04-holdout-batch-2-preregistration-lock.json",
        origin_revision="e4066512a6fb44cc3cc626871d59f75a6dc4bc9e",
        lock_sha256="",
        withdrawn_units=(),
        withdrawal_reference=None,
        additive_compatible_paths=("src/sigforge/contracts/risk_metrics.py",),
    ),
    "docs/audits/2026-11-04-unit-amendment-lock.json": HistoricLockOrigin(
        lock_relpath="docs/audits/2026-11-04-unit-amendment-lock.json",
        origin_revision="ce3ec9643e784f0cf67151474c54c00f4d68f353",
        lock_sha256="",
        withdrawn_units=(),
        withdrawal_reference=None,
        additive_compatible_paths=(),
    ),
}


def canonical_sha256(raw: bytes) -> str:
    """SHA-256 of bytes with CRLF normalized to LF (matches preregistration lock hash_rule)."""
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def _git_blob(root: Path, revision: str, relpath: str) -> bytes | None:
    try:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "blob", f"{revision}:{relpath}"],
            cwd=root,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _module_symbol_asts(source: bytes) -> dict[str, str] | None:
    """Extract normalized AST dumps for all top-level functions, classes, and constants."""
    try:
        tree = ast.parse(source.decode("utf-8"))
    except (UnicodeDecodeError, SyntaxError):
        return None
    symbols: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols[f"def:{node.name}"] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols[f"var:{target.id}"] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols[f"var:{node.target.id}"] = ast.dump(node, include_attributes=False)
    return symbols


def is_additive_python_compatible(origin_bytes: bytes, current_bytes: bytes) -> tuple[bool, list[str]]:
    """Verify every original top-level symbol is AST-identical in the current version."""
    orig_syms = _module_symbol_asts(origin_bytes)
    curr_syms = _module_symbol_asts(current_bytes)
    if orig_syms is None or curr_syms is None or not orig_syms:
        return False, ["UNPARSEABLE_OR_EMPTY_PYTHON_MODULE"]
    diffs: list[str] = []
    for key, expected_dump in sorted(orig_syms.items()):
        actual_dump = curr_syms.get(key)
        if actual_dump is None:
            diffs.append(f"MISSING_SYMBOL:{key}")
        elif actual_dump != expected_dump:
            diffs.append(f"MODIFIED_SYMBOL:{key}")
    return len(diffs) == 0, diffs


def verify_historic_lock_compatibility(
    lock_path: str | Path,
    *,
    root: str | Path,
    withdrawn_units: Iterable[str] = (),
    origins: Mapping[str, HistoricLockOrigin] | None = None,
) -> dict[str, Any]:
    """Verify a preregistration lock against current checkout and, if withdrawn, its git origin.

    Returns a structured verdict dict:
      - ``ok``: bool (True ONLY for exact worktree match OR verified withdrawn additive-only provenance)
      - ``status``: ``WORKTREE_EXACT`` | ``ORIGIN_COMPATIBLE_WITHDRAWN`` | ``LOCK_MISSING`` |
                    ``LOCK_TAMPERED`` | ``ORIGIN_MISMATCH`` | ``INCOMPATIBLE_DRIFT``
      - ``blocking_mismatches``: list[str] (empty iff ``ok`` is True)
      - ``worktree_drift``: list[str]
      - ``additive_compatible``: list[str]
      - ``origin_revision``: str | None
      - ``origin_matches``: int
    """
    root_path = Path(root).resolve()
    lpath = Path(lock_path)
    if not lpath.is_absolute():
        lpath = root_path / lpath
    if not lpath.is_file():
        return {
            "ok": False,
            "status": "LOCK_MISSING",
            "blocking_mismatches": [f"{lpath.name} (lock missing)"],
            "worktree_drift": [],
            "additive_compatible": [],
            "origin_revision": None,
            "origin_matches": 0,
        }

    lock_bytes = lpath.read_bytes()
    lock_data = json.loads(lock_bytes.decode("utf-8"))
    files = lock_data.get("files", {})
    if not isinstance(files, Mapping) or not files:
        return {
            "ok": False,
            "status": "LOCK_TAMPERED",
            "blocking_mismatches": [f"{lpath.name} (empty lock)"],
            "worktree_drift": [],
            "additive_compatible": [],
            "origin_revision": None,
            "origin_matches": 0,
        }

    worktree_drift: list[str] = []
    for rel, expected_sha in files.items():
        fpath = root_path / rel
        if not fpath.is_file() or canonical_sha256(fpath.read_bytes()) != expected_sha:
            worktree_drift.append(rel)

    if not worktree_drift:
        return {
            "ok": True,
            "status": "WORKTREE_EXACT",
            "blocking_mismatches": [],
            "worktree_drift": [],
            "additive_compatible": [],
            "origin_revision": None,
            "origin_matches": len(files),
        }

    try:
        lock_rel = lpath.resolve().relative_to(root_path).as_posix()
    except ValueError:
        lock_rel = lpath.name

    registry = origins if origins is not None else HISTORIC_LOCK_ORIGINS
    origin = registry.get(lock_rel)
    if origin is None:
        return {
            "ok": False,
            "status": "INCOMPATIBLE_DRIFT",
            "blocking_mismatches": list(worktree_drift),
            "worktree_drift": list(worktree_drift),
            "additive_compatible": [],
            "origin_revision": None,
            "origin_matches": 0,
        }

    # Verify the lock file itself matches its immutable git origin blob byte-for-byte.
    origin_lock_bytes = _git_blob(root_path, origin.origin_revision, origin.lock_relpath)
    if origin_lock_bytes is None or canonical_sha256(origin_lock_bytes) != canonical_sha256(lock_bytes):
        return {
            "ok": False,
            "status": "LOCK_TAMPERED",
            "blocking_mismatches": [f"{lock_rel} (origin lock mismatch)"],
            "worktree_drift": list(worktree_drift),
            "additive_compatible": [],
            "origin_revision": origin.origin_revision,
            "origin_matches": 0,
        }

    # Verify EVERY file in the lock against the pinned git origin revision.
    origin_matches = 0
    for rel, expected_sha in files.items():
        orig_blob = _git_blob(root_path, origin.origin_revision, rel)
        if orig_blob is None or canonical_sha256(orig_blob) != expected_sha:
            return {
                "ok": False,
                "status": "ORIGIN_MISMATCH",
                "blocking_mismatches": [f"{rel} (origin {origin.origin_revision[:12]} mismatch)"],
                "worktree_drift": list(worktree_drift),
                "additive_compatible": [],
                "origin_revision": origin.origin_revision,
                "origin_matches": origin_matches,
            }
        origin_matches += 1

    # Active (non-withdrawn) units can NEVER bypass exact worktree matching.
    lock_units = lock_data.get("units", [])
    if isinstance(lock_units, Mapping):
        unit_set = set(lock_units.keys())
    elif isinstance(lock_units, list):
        unit_set = {str(u) for u in lock_units}
    else:
        unit_set = set()
    withdrawn_set = set(withdrawn_units) | set(origin.withdrawn_units)
    all_withdrawn = bool(unit_set) and unit_set <= withdrawn_set and bool(origin.withdrawal_reference)

    additive_ok: list[str] = []
    blocking: list[str] = []
    for rel in worktree_drift:
        fpath = root_path / rel
        if (
            all_withdrawn
            and rel in origin.additive_compatible_paths
            and fpath.is_file()
            and rel.endswith(".py")
        ):
            orig_blob = _git_blob(root_path, origin.origin_revision, rel)
            if orig_blob is not None:
                compat, diffs = is_additive_python_compatible(orig_blob, fpath.read_bytes())
                if compat:
                    additive_ok.append(rel)
                    continue
                blocking.append(f"{rel} ({'; '.join(diffs)})")
                continue
        blocking.append(rel)

    if not blocking and all_withdrawn:
        return {
            "ok": True,
            "status": "ORIGIN_COMPATIBLE_WITHDRAWN",
            "blocking_mismatches": [],
            "worktree_drift": list(worktree_drift),
            "additive_compatible": additive_ok,
            "origin_revision": origin.origin_revision,
            "origin_matches": origin_matches,
            "withdrawal_reference": origin.withdrawal_reference,
        }

    return {
        "ok": False,
        "status": "INCOMPATIBLE_DRIFT",
        "blocking_mismatches": blocking,
        "worktree_drift": list(worktree_drift),
        "additive_compatible": additive_ok,
        "origin_revision": origin.origin_revision,
        "origin_matches": origin_matches,
    }
