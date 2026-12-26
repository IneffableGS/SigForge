#!/usr/bin/env python3
"""Lightweight WAL-consistent backup & isolated restore verification for SigForge cloud (D6).

Protects high-value, hard-to-replace state without stopping live services or duplicating
re-downloadable multi-gigabyte kline archives:
  - Uses SQLite Online Backup API (``conn.backup()``) for WAL-consistent snapshots of all
    operational, research, and forward-aux SQLite databases (never raw-copies active WAL files).
  - Archives research drafts, claims, exploration ledger, runs/results, strategy_builder,
    governance manifests, data manifests & download ledgers, archived L1/EVT runs, systemd units,
    and active Git revision metadata.
  - Excludes large re-downloadable kline DBs (``active_klines/klines_*.db``, ~13.3 GB) and
    Windows-reproducible CS-MAPT parquet partitions (~1.55 GB), documenting their exact recovery
    procedures and SHA256 manifests inside ``backup_manifest.json``.
  - Supports ``--verify-restore`` to extract into an isolated temporary directory and run
    ``PRAGMA integrity_check`` on every restored SQLite database without touching live services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sqlite_online_backup(src_db: Path, dst_db: Path) -> dict[str, Any]:
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{src_db.as_posix()}?mode=ro", uri=True, timeout=15.0)
    dst = sqlite3.connect(dst_db.as_posix())
    try:
        src.backup(dst, pages=200, sleep=0.01)
        dst.commit()
        check = str(dst.execute("PRAGMA integrity_check").fetchone()[0])
    finally:
        dst.close()
        src.close()
    return {
        "src": str(src_db),
        "size_bytes": dst_db.stat().st_size,
        "integrity_check": check,
        "sha256": _sha256_file(dst_db),
    }


def _copy_file_if_exists(src: Path, dst: Path) -> dict[str, Any] | None:
    if not src.is_file():
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return {"src": str(src), "size_bytes": dst.stat().st_size, "sha256": _sha256_file(dst)}


def _copy_tree_filtered(
    src_dir: Path,
    dst_dir: Path,
    *,
    exclude_suffixes: tuple[str, ...] = (".db", ".db-wal", ".db-shm", ".lock", ".parquet"),
) -> int:
    if not src_dir.is_dir():
        return 0
    copied = 0
    for p in sorted(src_dir.rglob("*")):
        if not p.is_file():
            continue
        if any(p.name.endswith(sfx) for sfx in exclude_suffixes):
            continue
        rel = p.relative_to(src_dir)
        target = dst_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
        copied += 1
    return copied


def create_backup(
    *,
    repo_dir: Path,
    data_dir: Path,
    backup_dir: Path,
    include_env: bool,
    retain: int,
    min_free_gb: float,
) -> dict[str, Any]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(backup_dir).free / (1024 ** 3)
    if free_gb < min_free_gb:
        raise RuntimeError(f"Insufficient free disk ({free_gb:.2f} GB < {min_free_gb:.2f} GB)")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_name = f"sigforge-consistent-{stamp}.tar.gz"
    archive_path = backup_dir / archive_name

    sqlite_records: dict[str, Any] = {}
    manifest_files: dict[str, Any] = {}
    tree_counts: dict[str, int] = {}

    with tempfile.TemporaryDirectory(prefix="sigforge-bk-") as tmp_str:
        stage = Path(tmp_str) / f"sigforge-backup-{stamp}"
        stage.mkdir(parents=True, exist_ok=True)

        # 1. Consistent SQLite Online Backups (top-level operational DBs + forward_aux.db + crypto_index/daily_bars.db)
        db_candidates: list[tuple[str, Path]] = []
        for p in sorted(data_dir.glob("*.db")):
            db_candidates.append((f"sqlite/research/{p.name}", p))
        for rel_name, sub_path in (
            ("sqlite/forward_aux/forward_aux.db", data_dir / "forward_aux" / "forward_aux.db"),
            ("sqlite/crypto_index/daily_bars.db", data_dir / "research" / "crypto_index" / "daily_bars.db"),
            ("sqlite/opt_data/analysis_traces.db", repo_dir / "data" / "analysis_traces.db"),
        ):
            if sub_path.is_file():
                db_candidates.append((rel_name, sub_path))

        for rel_key, src_db in db_candidates:
            sqlite_records[rel_key] = _sqlite_online_backup(src_db, stage / rel_key)

        # 2. Research state trees (drafts, claims, audit ledger, exploration ledger, runs/results, strategy_builder, archived runs)
        for label, src_tree, dst_sub in (
            ("research_state", data_dir / "research", stage / "trees" / "research"),
            ("strategy_builder", data_dir / "strategy_builder", stage / "trees" / "strategy_builder"),
            ("universe", data_dir / "universe", stage / "trees" / "universe"),
            ("forward_aux_rules", data_dir / "forward_aux" / "contract_rules", stage / "trees" / "forward_aux_contract_rules"),
            ("forward_aux_pit_roster", data_dir / "forward_aux" / "pit_roster", stage / "trees" / "forward_aux_pit_roster"),
            ("cs_mapt_archived_runs", data_dir / "cs_mapt_archived_runs", stage / "trees" / "cs_mapt_archived_runs"),
            ("governance_docs", repo_dir / "docs" / "governance", stage / "trees" / "governance_docs"),
            ("research_configs", repo_dir / "config" / "research", stage / "trees" / "research_configs"),
        ):
            tree_counts[label] = _copy_tree_filtered(src_tree, dst_sub)

        # 3. Data manifests & download ledgers (metadata only; excludes multi-GB klines & parquets)
        key_files = [
            ("manifests/active_klines/universe_snapshot.json", data_dir / "active_klines" / "universe_snapshot.json"),
            ("manifests/active_klines/sync_report.json", data_dir / "active_klines" / "sync_report.json"),
            ("manifests/active_klines/sync_history.ndjson", data_dir / "active_klines" / "sync_history.ndjson"),
            ("manifests/active_klines/coverage_quality_manifest.json", data_dir / "active_klines" / "coverage_quality_manifest.json"),
            ("manifests/active_klines_holdout/holdout_manifest.json", data_dir / "active_klines_holdout" / "holdout_manifest.json"),
            ("manifests/forward_aux/sync_report.json", data_dir / "forward_aux" / "sync_report.json"),
            ("manifests/forward_aux/sync_history.ndjson", data_dir / "forward_aux" / "sync_history.ndjson"),
            ("manifests/cs_mapt_recovery/minutes.json", data_dir / "cs_mapt_recovery" / "minutes_v1" / "minutes.json"),
            ("manifests/cs_mapt_recovery/funding.json", data_dir / "cs_mapt_recovery" / "funding_v1" / "funding.json"),
            ("manifests/cs_mapt_recovery/mark_valuation.json", data_dir / "cs_mapt_recovery" / "markPriceKlines_v1" / "valuation.json"),
            ("manifests/cs_mapt_recovery/index_valuation.json", data_dir / "cs_mapt_recovery" / "indexPriceKlines_v1" / "valuation.json"),
            ("manifests/cs_mapt_evidence/minute_cvd_manifest.json", data_dir / "cs_mapt_evidence" / "minute_cvd_manifest.json"),
            ("manifests/cs_mapt_multiyear/snapshot_manifest.json", data_dir / "cs_mapt_multiyear" / "snapshot_manifest.json"),
            ("manifests/pit_um_futures/pit_manifest.json", data_dir / "pit_um_futures" / "pit_manifest.json"),
            ("manifests/pit_um_crypto_snapshot/pit_crypto_snapshot_manifest.json", data_dir / "pit_um_crypto_snapshot" / "pit_crypto_snapshot_manifest.json"),
            ("governance_host/research_budget_frozen.json", Path("/etc/sigforge-governance/research_budget_frozen.json")),
        ]
        for rel_k, src_f in key_files:
            rec = _copy_file_if_exists(src_f, stage / rel_k)
            if rec is not None:
                manifest_files[rel_k] = rec

        # 4. Systemd unit files & runtime revision metadata
        sys_dir = Path("/etc/systemd/system")
        if sys_dir.is_dir():
            for unit in sorted(sys_dir.glob("sigforge-*")):
                if unit.is_file():
                    rec = _copy_file_if_exists(unit, stage / "systemd" / unit.name)
                    if rec:
                        manifest_files[f"systemd/{unit.name}"] = rec

        if include_env:
            env_path = Path("/etc/sigforge/research.env")
            if env_path.is_file():
                rec = _copy_file_if_exists(env_path, stage / "etc_sigforge" / "research.env")
                if rec:
                    manifest_files["etc_sigforge/research.env"] = rec

        git_rev = "unknown"
        try:
            git_rev = subprocess.check_output(
                ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:  # noqa: BLE001
            pass

        backup_manifest = {
            "schema_version": "sigforge_cloud_backup/1",
            "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "stamp": stamp,
            "git_revision": git_rev,
            "data_dir": str(data_dir),
            "repo_dir": str(repo_dir),
            "include_env_secrets": bool(include_env),
            "backup_method": "SQLite Online Backup API (WAL-consistent, zero-downtime) + filtered metadata/evidence trees",
            "excluded_large_reproducible_assets": {
                "active_klines_dbs": "13.3 GB (re-downloadable from Binance Data Vision via scripts/research/sync_active_klines.py; download ledgers & manifests backed up)",
                "cs_mapt_parquet_partitions": "1.55 GB (immutable copy held on Windows host D:\\SigForge-cs-mapt-recovery-20261220 & D:\\SigForge-cs-mapt-evidence-20261221; SHA256 manifests backed up)",
            },
            "sqlite_backups": sqlite_records,
            "tree_file_counts": tree_counts,
            "manifest_files": manifest_files,
        }
        (stage / "backup_manifest.json").write_text(
            json.dumps(backup_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        old_umask = os.umask(0o077)
        try:
            with tarfile.open(archive_path, "w:gz") as tf:
                tf.add(stage, arcname=stage.name)
        finally:
            os.umask(old_umask)

    archive_sha = _sha256_file(archive_path)
    sha_path = archive_path.with_suffix(".gz.sha256")
    sha_path.write_text(f"{archive_sha}  {archive_path.name}\n", encoding="utf-8")
    os.chmod(archive_path, 0o600)
    os.chmod(sha_path, 0o600)

    # Retention pruning (keep newest N archives)
    existing = sorted(backup_dir.glob("sigforge-consistent-*.tar.gz"), key=lambda p: p.name, reverse=True)
    pruned: list[str] = []
    for old_arc in existing[max(1, retain):]:
        old_arc.unlink(missing_ok=True)
        old_arc.with_suffix(".gz.sha256").unlink(missing_ok=True)
        pruned.append(old_arc.name)

    return {
        "status": "OK",
        "archive_path": str(archive_path),
        "archive_size_mb": round(archive_path.stat().st_size / (1024 ** 2), 3),
        "archive_sha256": archive_sha,
        "sha256_file": str(sha_path),
        "sqlite_count": len(sqlite_records),
        "sqlite_all_integrity_ok": all(v["integrity_check"] == "ok" for v in sqlite_records.values()),
        "tree_file_counts": tree_counts,
        "manifest_files_count": len(manifest_files),
        "pruned_old_archives": pruned,
        "free_disk_gb_after": round(shutil.disk_usage(backup_dir).free / (1024 ** 3), 2),
    }


def verify_isolated_restore(archive_path: Path) -> dict[str, Any]:
    """Extract archive into an isolated temp directory and verify SHA256 + every SQLite DB + JSON manifests."""
    sha_file = archive_path.with_suffix(".gz.sha256")
    expected_sha = sha_file.read_text(encoding="utf-8").split()[0].strip() if sha_file.is_file() else None
    actual_sha = _sha256_file(archive_path)
    sha_match = (expected_sha == actual_sha) if expected_sha else True

    sqlite_checks: dict[str, str] = {}
    manifest_checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="sigforge-restore-verify-") as tmp_str:
        out_root = Path(tmp_str)
        with tarfile.open(archive_path, "r:gz") as tf:
            tf.extractall(out_root, filter="data")
        roots = [p for p in out_root.iterdir() if p.is_dir()]
        if not roots:
            raise RuntimeError("Empty archive")
        extracted = roots[0]
        manifest = json.loads((extracted / "backup_manifest.json").read_text(encoding="utf-8"))

        for rel_db, meta in (manifest.get("sqlite_backups") or {}).items():
            db_file = extracted / rel_db
            if not db_file.is_file():
                sqlite_checks[rel_db] = "MISSING"
                continue
            if _sha256_file(db_file) != meta.get("sha256"):
                sqlite_checks[rel_db] = "SHA256_MISMATCH"
                continue
            conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True)
            try:
                sqlite_checks[rel_db] = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            finally:
                conn.close()

        for rel_f, meta in (manifest.get("manifest_files") or {}).items():
            fp = extracted / rel_f
            ok = fp.is_file() and _sha256_file(fp) == meta.get("sha256")
            if ok and fp.suffix == ".json":
                json.loads(fp.read_text(encoding="utf-8"))
            manifest_checks[rel_f] = ok

    all_ok = (
        sha_match
        and all(v == "ok" for v in sqlite_checks.values())
        and all(manifest_checks.values())
    )
    return {
        "status": "RESTORE_VERIFIED_OK" if all_ok else "RESTORE_VERIFICATION_FAILED",
        "archive_path": str(archive_path),
        "archive_sha256_match": sha_match,
        "sqlite_verified_count": len(sqlite_checks),
        "sqlite_all_ok": all(v == "ok" for v in sqlite_checks.values()),
        "sqlite_details": sqlite_checks,
        "manifest_files_verified": len(manifest_checks),
        "manifest_files_all_ok": all(manifest_checks.values()),
        "live_services_touched": False,
        "live_data_overwritten": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-dir", default="/opt/sigforge")
    parser.add_argument("--data-dir", default="/data/sigforge/research")
    parser.add_argument("--backup-dir", default="/data/sigforge/backups")
    parser.add_argument("--include-env", action="store_true", help="Include /etc/sigforge/research.env (root-only 600 archive)")
    parser.add_argument("--retain", type=int, default=7, help="Number of consistent archives to retain")
    parser.add_argument("--min-free-gb", type=float, default=5.0)
    parser.add_argument("--verify-restore", action="store_true", help="Run isolated restore verification on created archive")
    parser.add_argument("--verify-only", default=None, help="Verify restore of an existing archive path without creating new backup")
    args = parser.parse_args(argv)

    if args.verify_only:
        res = verify_isolated_restore(Path(args.verify_only))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "RESTORE_VERIFIED_OK" else 1

    bk = create_backup(
        repo_dir=Path(args.repo_dir),
        data_dir=Path(args.data_dir),
        backup_dir=Path(args.backup_dir),
        include_env=bool(args.include_env),
        retain=max(1, args.retain),
        min_free_gb=args.min_free_gb,
    )
    out: dict[str, Any] = {"backup": bk}
    if args.verify_restore:
        out["isolated_restore_verify"] = verify_isolated_restore(Path(bk["archive_path"]))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    ok = bk["sqlite_all_integrity_ok"] and (
        not args.verify_restore or out["isolated_restore_verify"]["status"] == "RESTORE_VERIFIED_OK"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
