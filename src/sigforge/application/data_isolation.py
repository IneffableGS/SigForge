"""Small-live data isolation verification (Production Hardening Phase 3).

The small-live experiment must never touch canonical / phase13 / soak data.
This module snapshots those paths (mtime + SHA-256) and reports any change,
addition or removal caused by building/running a small-live app.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Paths (relative to repo root) that small_live must never write.
CANONICAL_REL_PATTERNS: tuple[str, ...] = (
    "data/alpha_lifecycle.db",
    "data/alpha_drafts.json",
    "data/phase10_r1",
    "data/factor_panel_phase10.db",
    "data/claim_*",
    "data/ohlcv_history_phase13.db",
    "data/factor_panel_phase13.db",
    "data/phase13_*",
    "data/sigforge.db",
    "data/soak_testnet",
    # CWD-relative leak paths for providers/traces that must stay disabled in
    # an isolated small_live runtime (approved design §4/§5).
    "data/santiment",
    "data/traces",
    "etf_flow",
    "liquidation_rollup.db",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_paths(root: str | Path) -> list[Path]:
    """Expand canonical rel patterns into existing paths (dirs or files)."""

    root = Path(root)
    found: list[Path] = []
    for pattern in CANONICAL_REL_PATTERNS:
        matches = list(root.glob(pattern))
        found.extend(m for m in matches if m.exists())
    return sorted(set(found))


def snapshot_isolation(root: str | Path) -> dict[str, dict[str, Any]]:
    """Snapshot (sha256, mtime_ns, size) for every canonical path."""

    snapshot: dict[str, dict[str, Any]] = {}
    for path in canonical_paths(root):
        rel = str(path.relative_to(root)).replace("\\", "/")
        if path.is_dir():
            snapshot[rel] = {"type": "dir", "mtime_ns": path.stat().st_mtime_ns}
            continue
        st = path.stat()
        snapshot[rel] = {
            "type": "file",
            "sha256": _sha256(path),
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
        }
    return snapshot


def diff_isolation(
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
) -> dict[str, list[str]]:
    """Report changed / added / removed canonical paths."""

    changed = sorted(
        rel
        for rel in before
        if rel in after and after[rel] != before[rel]
    )
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    return {"changed": changed, "added": added, "removed": removed}


def data_dir_is_isolated(data_dir: str | Path, root: str | Path) -> tuple[bool, str]:
    """Fail-closed check: small-live data dir must not be the canonical root
    data dir or the soak data dir."""

    data = Path(data_dir).resolve()
    root = Path(root).resolve()
    canonical = (root / "data").resolve()
    soak = (root / "data" / "soak_testnet").resolve()
    if data == canonical:
        return False, "data_dir must not be the canonical data/ dir"
    if data == soak or soak in data.parents:
        return False, "data_dir must not be under data/soak_testnet"
    if canonical in data.parents and data.name != "small_live":
        return False, "data_dir under data/ must be data/small_live"
    return True, "data_dir isolated"


@dataclass(frozen=True)
class IsolationReport:
    isolated: bool
    reason: str
    diff: dict[str, list[str]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "isolated": self.isolated,
            "reason": self.reason,
            "diff": self.diff,
        }
