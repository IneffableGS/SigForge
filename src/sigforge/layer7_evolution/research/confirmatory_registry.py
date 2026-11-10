"""Confirmatory test registry (``docs/registries/confirmatory_tests.json``).

The layered certification standard deflates a candidate's Sharpe by the number of
confirmatory tests the whole project has run (DSR number of trials, certification
proposal 2026-11-04 §9). The count is the number of registry entries; the counting rule
is stated in the file. Fail-closed: a missing, unreadable or inconsistent registry
raises, and the certification standard turns that into UNKNOWN, never a pass.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path("docs/registries/confirmatory_tests.json")
_ROOT = Path(__file__).resolve().parents[4]


class ConfirmatoryRegistryError(ValueError):
    """The registry cannot be trusted as a trial count."""


def load_confirmatory_tests(path: Path | str = DEFAULT_PATH, *, root: Path | str = _ROOT) -> dict[str, list[dict[str, Any]]]:
    """The registry's ``entries`` (validated: unique ids, existing evidence paths) and ``not_counted`` units."""
    root = Path(root)
    full = Path(path) if Path(path).is_absolute() else root / path
    try:
        document = json.loads(full.read_text(encoding="utf-8"))
        entries = document["entries"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ConfirmatoryRegistryError(f"registry unreadable: {full}: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise ConfirmatoryRegistryError("registry has no entries")
    ids = [e.get("unit_id") for e in entries if isinstance(e, dict)]
    if len(ids) != len(entries) or not all(ids) or len(set(ids)) != len(ids):
        raise ConfirmatoryRegistryError("every entry needs a unique unit_id")
    missing = [e["evidence_ref"] for e in entries if not e.get("evidence_ref") or not (root / e["evidence_ref"]).exists()]
    if missing:
        raise ConfirmatoryRegistryError(f"evidence missing: {missing}")
    not_counted = document.get("not_counted") or []
    return {"entries": entries, "not_counted": [u for u in not_counted if isinstance(u, dict)]}


def confirmatory_test_count(path: Path | str = DEFAULT_PATH, *, root: Path | str = _ROOT) -> int:
    """Number of confirmatory tests; every entry needs a unique id and an existing evidence path."""
    return len(load_confirmatory_tests(path, root=root)["entries"])
