"""C4 — deterministic production run manifest (read-only; no runtime randomness in identity).

``reproducible_hash`` is derived only from deterministic inputs (code/config/model/
schema/mode); ``run_id`` is a timestamp identity, never part of reproducibility.
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from sigforge.persistence.dependency_fingerprint import declared_dependency_fingerprint


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hash_map(files: tuple[str, ...], root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in files:
        path = root / rel
        if path.is_file():
            out[rel] = sha256_file(path)
    return out


def _hash_dir(rel_dir: str, root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    base = root / rel_dir
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = sha256_file(path)
    return out


def reproducible_hash(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def model_artifact_identity(artifact_dir: str | Path) -> str | None:
    """Deterministic identity of an artifact directory (manifest same-source).

    Hashes the sorted per-file sha256 map of the artifact directory. This is an
    artifact-directory identity — NOT a proof of which model(s) a specific
    decision selected. Returns None when the directory is unavailable (the
    caller keeps the provenance field missing rather than fabricating a hash).
    """
    path = Path(artifact_dir)
    if not path.is_dir():
        return None
    file_map: dict[str, str] = {}
    try:
        for file in sorted(path.rglob("*")):
            if file.is_file():
                rel = file.relative_to(path).as_posix()
                file_map[rel] = sha256_file(file)
    except OSError:
        return None
    return reproducible_hash(file_map)


def build_run_manifest(
    *,
    root: str | Path,
    config_files: tuple[str, ...],
    model_artifact_dir: str,
    schema_files: tuple[str, ...],
    mode: str,
    pyproject_file: str = "pyproject.toml",
) -> dict[str, Any]:
    root = Path(root).resolve()
    try:
        head = (
            subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=30,
            ).stdout.strip()
            or ""
        )
        dirty = (
            subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=30,
            ).stdout.strip()
            != ""
        )
    except Exception:  # noqa: BLE001 - manifest must not raise on git absence
        head, dirty = "", False
    deterministic = {
        "code": {"git_head": head, "git_dirty": dirty},
        "config": _hash_map(config_files, root),
        "model": _hash_dir(model_artifact_dir, root),
        "schema": _hash_map(schema_files, root),
        "dependency": declared_dependency_fingerprint(root / pyproject_file),
        "mode": mode,
    }
    return {
        **deterministic,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "run_id": datetime.now(timezone.utc).isoformat(),
        "reproducible_hash": reproducible_hash(deterministic),
    }
