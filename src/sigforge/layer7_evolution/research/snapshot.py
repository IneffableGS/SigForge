"""Immutable research dataset snapshot + manifest + fingerprint.

Freezes the SOL 1h raw artifacts and the 19-symbol panel DB into a snapshot
directory so research no longer depends on the live-updated Phase 13 DB. The
manifest carries per-dataset sha256 fingerprints and a snapshot-level
fingerprint; loaders verify it before use (fail-closed on mismatch).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _panel_summary(db_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(str(db_path))
    rows = conn.execute("SELECT symbol, COUNT(*), MIN(ts), MAX(ts) FROM ohlcv_history GROUP BY symbol").fetchall()
    conn.close()
    return {
        "symbols": len(rows),
        "rows_per_symbol": {r[0]: r[1] for r in rows},
        "min_ts": min(r[2] for r in rows),
        "max_ts": max(r[3] for r in rows),
    }


def create_snapshot(
    *,
    snapshot_dir: str | Path,
    sol_klines: str | Path | None = None,
    sol_funding: str | Path | None = None,
    panel_db: str | Path | None = None,
    label: str,
    l1_db: str | Path | None = None,
    probe_manifest: dict[str, Any] | str | Path | None = None,
    coverage_audit: dict[str, Any] | str | Path | None = None,
    acquisition_manifest: dict[str, Any] | str | Path | None = None,
    include_research_datasets: bool = True,
) -> dict[str, Any]:
    target = Path(snapshot_dir)
    target.mkdir(parents=True, exist_ok=True)
    core = {
        "label": label,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "datasets": {},
    }
    if include_research_datasets:
        if sol_klines is None or sol_funding is None or panel_db is None:
            raise ValueError(
                "research datasets require sol_klines, sol_funding and panel_db"
            )
        sol_dir = target / "sol_1h"
        panel_dir = target / "panel"
        sol_dir.mkdir(exist_ok=True)
        panel_dir.mkdir(exist_ok=True)

        klines_dst = sol_dir / "klines_1h.csv"
        funding_dst = sol_dir / "funding.csv"
        panel_dst = panel_dir / "ohlcv_history_phase13.db"
        shutil.copyfile(Path(sol_klines), klines_dst)
        shutil.copyfile(Path(sol_funding), funding_dst)
        shutil.copyfile(Path(panel_db), panel_dst)

        import pandas as pd

        klines = pd.read_csv(klines_dst)
        funding = pd.read_csv(funding_dst)
        core["datasets"].update(
            {
                "sol_1h_klines": {
                    "file": "sol_1h/klines_1h.csv",
                    "sha256": _sha256(klines_dst),
                    "rows": int(len(klines)),
                    "first": str(klines["timestamp_utc"].min()),
                    "last": str(klines["timestamp_utc"].max()),
                },
                "sol_1h_funding": {
                    "file": "sol_1h/funding.csv",
                    "sha256": _sha256(funding_dst),
                    "rows": int(len(funding)),
                    "first": str(funding["timestamp_utc"].min()),
                    "last": str(funding["timestamp_utc"].max()),
                },
                "panel_19x4h": {
                    "file": "panel/ohlcv_history_phase13.db",
                    "sha256": _sha256(panel_dst),
                    **_panel_summary(panel_dst),
                },
            }
        )
    if l1_db is not None:
        from sigforge.layer7_evolution.research.microstructure import (
            MicrostructureStore,
        )

        l1_dir = target / "l1"
        l1_dir.mkdir(exist_ok=True)
        l1_dst = l1_dir / "l1_snapshots.db"
        shutil.copyfile(Path(l1_db), l1_dst)
        store = MicrostructureStore(l1_dst)
        conn = sqlite3.connect(str(l1_dst))
        symbols = conn.execute(
            "SELECT COUNT(DISTINCT symbol) FROM l1_snapshots"
        ).fetchone()[0]
        conn.close()
        core["datasets"]["l1_book_ticker"] = {
            "file": "l1/l1_snapshots.db",
            "sha256": _sha256(l1_dst),
            "rows": int(store.count()),
            "symbols": int(symbols),
        }
    for key, value, fname in (
        ("l1_probe_manifest", probe_manifest, "l1/probe_manifest.json"),
        ("l1_coverage_audit", coverage_audit, "l1/coverage_audit.json"),
        ("l1_acquisition_manifest", acquisition_manifest, "l1/acquisition_manifest.json"),
    ):
        if value is None:
            continue
        dst = target / fname
        if isinstance(value, dict):
            dst.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
        else:
            shutil.copyfile(Path(value), dst)
        core["datasets"][key] = {
            "file": fname,
            "sha256": _sha256(dst),
        }
    core["fingerprint"] = hashlib.sha256(
        json.dumps(core, sort_keys=True).encode("utf-8")
    ).hexdigest()
    manifest = dict(core)
    (target / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return manifest


def load_snapshot_manifest(snapshot_dir: str | Path) -> dict[str, Any]:
    manifest_path = Path(snapshot_dir) / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError("snapshot manifest missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fingerprint = hashlib.sha256(
        json.dumps({k: v for k, v in manifest.items() if k != "fingerprint"}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if fingerprint != manifest.get("fingerprint"):
        raise ValueError("snapshot manifest fingerprint mismatch (tampered/partial)")
    for key, meta in manifest["datasets"].items():
        actual = _sha256(Path(snapshot_dir) / meta["file"])
        if actual != meta["sha256"]:
            raise ValueError(f"snapshot file fingerprint mismatch: {key}")
    return manifest


def resolve_research_paths(
    snapshot_dir: str | Path | None,
) -> tuple[Path, Path, Path]:
    """Return (sol_klines, sol_funding, panel_db) from a verified snapshot,
    or the live paths when no snapshot is supplied (research should use a
    snapshot for reproducibility)."""
    if snapshot_dir is None:
        return (
            Path("data/production_alpha/sol_usdt/raw/klines_1h.csv"),
            Path("data/production_alpha/sol_usdt/raw/funding.csv"),
            Path("data/ohlcv_history_phase13.db"),
        )
    load_snapshot_manifest(snapshot_dir)
    root = Path(snapshot_dir)
    return (
        root / "sol_1h" / "klines_1h.csv",
        root / "sol_1h" / "funding.csv",
        root / "panel" / "ohlcv_history_phase13.db",
    )


def resolve_l1_snapshot(
    snapshot_dir: str | Path | None,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Return (l1_store_path, probe_manifest) from a verified snapshot.

    None/None when the snapshot (or no snapshot) carries no data layer dataset; this is
    the fail-closed state (venue cost stays UNKNOWN).
    """
    if snapshot_dir is None:
        return None, None
    manifest = load_snapshot_manifest(snapshot_dir)
    root = Path(snapshot_dir)
    if "l1_book_ticker" not in manifest.get("datasets", {}):
        return None, None
    l1_path = root / "l1" / "l1_snapshots.db"
    probe_path = root / "l1" / "probe_manifest.json"
    probe_manifest: dict[str, Any] | None = None
    if probe_path.exists():
        probe_manifest = json.loads(probe_path.read_text(encoding="utf-8"))
    return l1_path, probe_manifest


def ensure_snapshot_required(snapshot_dir: str | Path | None) -> Path:
    """Certification-grade research fails closed without an immutable snapshot."""
    if snapshot_dir is None:
        raise SystemExit(
            "certification-grade research requires --snapshot <immutable snapshot> "
            "(live Phase 13 DB is never an allowed certification data source)"
        )
    load_snapshot_manifest(snapshot_dir)
    return Path(snapshot_dir)
