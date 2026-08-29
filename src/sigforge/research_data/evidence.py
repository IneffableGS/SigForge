"""Shared research-data evidence helpers (canonical manifest / hash / fingerprint).

Reusable across canonical datasets (orderflow aggTrades, BBO, OI/basis, ...).
Also provides the L0-L5 evidence level declaration with an explicit guard:
book-state invariants (L2) are never a substitute for event completeness (L3)
or source completeness (L4).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint_of(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def verify_rebuild(builder: Callable[[], dict[str, Any]]) -> tuple[str, str]:
    """Run the manifest builder twice; FAIL-CLOSED on fingerprint mismatch."""
    fp1 = fingerprint_of(builder())
    fp2 = fingerprint_of(builder())
    if fp1 != fp2:
        raise RuntimeError(f"rebuild fingerprint mismatch {fp1} != {fp2}")
    return fp1, fp2


def declare_levels(
    achieved: dict[str, bool],
    *,
    event_completeness_proof: bool = False,
    source_completeness_proof: bool = False,
) -> dict[str, bool]:
    """Declare achieved L0-L5 evidence levels.

    L3 (event completeness) requires ``event_completeness_proof``; L4 (source
    completeness) requires ``source_completeness_proof``. Without the
    corresponding proof, claiming L3/L4 raises (fail-closed). L2 (book-state
    invariants) is never sufficient for L3/L4.
    """
    levels = {
        "L0": achieved.get("L0", False),
        "L1": achieved.get("L1", False),
        "L2": achieved.get("L2", False),
        "L3": achieved.get("L3", False),
        "L4": achieved.get("L4", False),
        "L5": achieved.get("L5", False),
    }
    if levels["L3"] and not event_completeness_proof:
        raise ValueError("L3 (event completeness) requires explicit proof")
    if levels["L4"] and not source_completeness_proof:
        raise ValueError("L4 (source completeness) requires explicit proof")
    return levels


def assert_not_completeness_claim(*, invariants_ok: bool) -> None:
    """L2 invariants must never be presented as completeness evidence."""
    if invariants_ok:
        return
    raise ValueError("book-state invariants are not completeness evidence")
