"""Deterministic decision-environment stamp (truth invariant T6, ADR-0515).

Provides the repo-local deterministic inputs for ``build_provenance_v2``:
code version (git HEAD + dirty), config hash (active repo config file) and
declared-dependency fingerprint. Values are cached per (repo_root, config_file)
and never raise: any unavailable input degrades to None so the provenance
record is explicitly PARTIAL rather than fabricated.
"""

from __future__ import annotations

import functools
import hashlib
import subprocess
from pathlib import Path

from sigforge.persistence.dependency_fingerprint import declared_dependency_fingerprint


def _git_version(root: Path) -> str:
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        dirty = (
            subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout.strip()
            != ""
        )
        return f"{head}{'-dirty' if dirty else ''}" if head else ""
    except Exception:  # noqa: BLE001 - stamp must not raise on git absence
        return ""


def _config_hash(root: Path, config_file: str) -> str | None:
    path = root / config_file
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    except OSError:
        return None


@functools.lru_cache(maxsize=8)
def decision_environment_stamp(
    *,
    repo_root: str | Path = ".",
    config_file: str = "config/sigforge.yaml",
) -> dict:
    root = Path(repo_root).resolve()
    code = _git_version(root)
    dep = declared_dependency_fingerprint(root / "pyproject.toml")
    return {
        "code_version": code or None,
        "config_hash": _config_hash(root, config_file),
        "dependency_fingerprint": dep or None,
        "timezone": "UTC",
    }
