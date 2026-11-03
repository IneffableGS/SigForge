"""Deterministic declared-dependency fingerprint (truth invariant T6, ADR-0515).

Canonical source: ``pyproject.toml`` declared dependency sections
(``[project].dependencies``, ``[project].optional-dependencies``,
``[build-system].requires``). The fingerprint is deterministic and repo-local.

Scope (documented PARTIAL, never fabricated): the repo has no dependency
lockfile (no requirements.txt / poetry.lock / uv.lock as of 2026-09-02),
so installed/transitive versions are NOT captured. ``dependency_fingerprint``
therefore covers declared requirements only; a missing/unparseable pyproject
returns "" (explicit absence, not a fake value).
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any


def _normalize_dependencies(data: dict[str, Any]) -> dict[str, Any]:
    project = data.get("project") or {}
    deps = project.get("dependencies") or []
    optional = project.get("optional-dependencies") or {}
    build = data.get("build-system") or {}
    return {
        "dependencies": sorted(str(d) for d in deps),
        "optional-dependencies": {
            str(k): sorted(str(v) for v in vals)
            for k, vals in sorted(optional.items())
        },
        "build-system-requires": sorted(str(r) for r in (build.get("requires") or [])),
    }


def declared_dependency_fingerprint(pyproject_path: str | Path) -> str:
    """sha256 over declared dependency sections; "" when pyproject unavailable."""
    path = Path(pyproject_path)
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    normalized = _normalize_dependencies(data)
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
