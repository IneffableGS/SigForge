"""Shared research-data evidence helpers (canonical manifest / hash / fingerprint).

Reusable across canonical datasets (orderflow aggTrades, BBO, OI/basis, ...).
Also provides the L0-L5 evidence level declaration with an explicit guard:
book-state invariants (L2) are never a substitute for event completeness (research layer)
or source completeness (decision layer).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Iterable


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


def verify_rebuild(
    builder: Callable[..., dict[str, Any]],
    *,
    args: Any = None,
) -> tuple[str, str]:
    """Run the manifest builder twice; FAIL-CLOSED on fingerprint mismatch.

    ``args`` (optional) is forwarded to the builder: pass a tuple of positional
    args (or a single value), matching the planned
    ``verify_rebuild(manifest_builder, *, args)`` interface.
    """

    def _build() -> dict[str, Any]:
        if args is None:
            return builder()
        if isinstance(args, tuple):
            return builder(*args)
        return builder(args)

    fp1 = fingerprint_of(_build())
    fp2 = fingerprint_of(_build())
    if fp1 != fp2:
        raise RuntimeError(f"rebuild fingerprint mismatch {fp1} != {fp2}")
    return fp1, fp2


def build_manifest(
    symbols: Iterable[str],
    days: Iterable[str],
    root: Path,
    reader: Callable[[str, str, Path], tuple[Path, Any] | None],
    validator: Callable[[Any, str], dict[str, Any]],
) -> dict[str, Any]:
    """Generalized canonical manifest over symbol x day objects.

    ``reader(symbol, day, root)`` returns ``(object_path, payload)`` or ``None``
    when the object is absent; ``validator(payload, label)`` returns stats that
    must include ``rows`` and raises on invalid payload (fail-closed). The
    output shape matches the orderflow manifest: nested sha256/rows per
    symbol/day, sorted days, and total_rows.
    """
    root = Path(root)
    manifest: dict[str, Any] = {
        "source": "canonical",
        "dataset_type": "canonical_daily",
        "symbols": {},
        "days": sorted(set(days)),
    }
    total_rows = 0
    for symbol in sorted(set(symbols)):
        sym_entries: dict[str, Any] = {}
        for day in sorted(set(days)):
            found = reader(symbol, day, root)
            if found is None:
                continue
            path, payload = found
            stats = validator(payload, f"{symbol}-{day}")
            entry: dict[str, Any] = {
                "sha256": sha256_file(path),
                "rows": stats["rows"],
            }
            for key, value in stats.items():
                if key not in entry:
                    entry[key] = value
            sym_entries[day] = entry
            total_rows += stats["rows"]
        manifest["symbols"][symbol] = sym_entries
    manifest["total_rows"] = total_rows
    return manifest


def declare_levels(
    achieved: dict[str, bool],
    *,
    event_completeness_proof: bool = False,
    source_completeness_proof: bool = False,
) -> dict[str, bool]:
    """Declare achieved L0-L5 evidence levels.

    Research layer (event completeness) requires ``event_completeness_proof``; decision layer (source
    completeness) requires ``source_completeness_proof``. Without the
    corresponding proof, claiming research layer/decision layer raises (fail-closed). L2 (book-state
    invariants) is never sufficient for research layer/decision layer.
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
    """Forecast layer invariants must never be presented as completeness evidence."""
    if invariants_ok:
        return
    raise ValueError("book-state invariants are not completeness evidence")
