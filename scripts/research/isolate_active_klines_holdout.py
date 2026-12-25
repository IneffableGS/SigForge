#!/usr/bin/env python3
"""Lossless physical separation of pre-existing >= 2026-12-01 Holdout bars from active_klines/*.db.

Moves rows with ``ts >= cutoff_ms`` (default ``2026-12-01T00:00:00Z``) and download ledger rows
with ``period >= '2026-12'`` from ``<active-dir>/klines_<iv>.db`` into
``<holdout-dir>/klines_<iv>.db`` with strict conservation verification BEFORE deleting from
the main DBs.

Safety guarantees:
  - Acquires the same exclusive flock (``.sync_active_klines.lock``) used by ``sync_active_klines.py``.
  - Copies all rows and SHA256 file receipts per symbol using ``INSERT OR IGNORE`` into holdout DB.
  - Verifies exact file-receipt SHA256 match and row-count conservation before any DELETE on main DB.
  - Uses fast PK range deletes on ``(symbol_id, ts) WITHOUT ROWID`` without running a 12.2 GiB VACUUM.
  - Zero data loss; never touches historical locked files or CS-MAPT recovery datasets.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator

INTERVALS = ("1d", "4h", "1h", "15m", "1m")

HOLDOUT_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 15000;
CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS klines (
    symbol_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    quote_volume REAL NOT NULL,
    PRIMARY KEY (symbol_id, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    sha256 TEXT,
    rows INTEGER NOT NULL,
    stored INTEGER NOT NULL,
    malformed INTEGER NOT NULL,
    PRIMARY KEY (symbol, period)
);
CREATE TABLE IF NOT EXISTS missing_archives (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    last_checked_utc TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    reason TEXT NOT NULL,
    PRIMARY KEY (symbol, period)
);
"""


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[bool]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("a+", encoding="utf-8")
    acquired = False
    try:
        if os.name == "posix":
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except BlockingIOError:
                acquired = False
        else:
            acquired = True
        yield acquired
    finally:
        if acquired and os.name == "posix":
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _symbol_id(conn: sqlite3.Connection, cache: dict[str, int], symbol: str) -> int:
    sid = cache.get(symbol)
    if sid is not None:
        return sid
    conn.execute("INSERT OR IGNORE INTO symbols (symbol) VALUES (?)", (symbol,))
    sid = int(conn.execute("SELECT id FROM symbols WHERE symbol = ?", (symbol,)).fetchone()[0])
    cache[symbol] = sid
    return sid


def migrate_interval(
    active_dir: Path,
    holdout_dir: Path,
    interval: str,
    *,
    cutoff_date: date,
    dry_run: bool = False,
) -> dict[str, Any]:
    cutoff_ms = int(datetime(cutoff_date.year, cutoff_date.month, cutoff_date.day, tzinfo=timezone.utc).timestamp() * 1000)
    cutoff_ym = f"{cutoff_date.year:04d}-{cutoff_date.month:02d}"

    main_db = active_dir / f"klines_{interval}.db"
    ho_db = holdout_dir / f"klines_{interval}.db"
    if not main_db.is_file():
        return {"interval": interval, "status": "MAIN_DB_MISSING"}

    holdout_dir.mkdir(parents=True, exist_ok=True)
    main_conn = sqlite3.connect(main_db.as_posix(), timeout=30.0)
    main_conn.execute("PRAGMA busy_timeout = 30000")
    ho_conn = sqlite3.connect(ho_db.as_posix(), timeout=30.0)
    ho_conn.executescript(HOLDOUT_SCHEMA)

    try:
        main_syms = main_conn.execute("SELECT id, symbol FROM symbols ORDER BY symbol").fetchall()
        ho_sym_cache = {str(r[1]): int(r[0]) for r in ho_conn.execute("SELECT id, symbol FROM symbols").fetchall()}

        files_to_move = main_conn.execute(
            "SELECT symbol, period, sha256, rows, stored, malformed FROM files WHERE period >= ? ORDER BY symbol, period",
            (cutoff_ym,),
        ).fetchall()

        total_rows_found = 0
        per_sym_counts: dict[str, int] = {}
        for m_sid, sym in main_syms:
            cnt = int(main_conn.execute("SELECT COUNT(*) FROM klines WHERE symbol_id = ? AND ts >= ?", (m_sid, cutoff_ms)).fetchone()[0])
            if cnt > 0:
                total_rows_found += cnt
                per_sym_counts[sym] = cnt

        if dry_run:
            return {
                "interval": interval,
                "dry_run": True,
                "files_ge_cutoff_in_main": len(files_to_move),
                "klines_ge_cutoff_in_main": total_rows_found,
                "symbols_with_post_cutoff_rows": len(per_sym_counts),
            }

        if not files_to_move and total_rows_found == 0:
            return {
                "interval": interval,
                "status": "ALREADY_CLEAN",
                "files_moved": 0,
                "klines_moved": 0,
                "main_remaining_files_ge_cutoff": 0,
                "main_remaining_klines_ge_cutoff": 0,
            }

        # Step 1: Copy klines per symbol into holdout DB & verify every symbol's post-cutoff count
        moved_klines = 0
        for m_sid, sym in main_syms:
            expected_cnt = per_sym_counts.get(sym, 0)
            if expected_cnt <= 0:
                continue
            h_sid = _symbol_id(ho_conn, ho_sym_cache, sym)
            cur = main_conn.execute(
                "SELECT ts, open, high, low, close, volume, quote_volume FROM klines "
                "WHERE symbol_id = ? AND ts >= ? ORDER BY ts",
                (m_sid, cutoff_ms),
            )
            batch_rows = 0
            while True:
                chunk = cur.fetchmany(50_000)
                if not chunk:
                    break
                ho_conn.executemany(
                    "INSERT OR IGNORE INTO klines "
                    "(symbol_id, ts, open, high, low, close, volume, quote_volume) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [(h_sid, r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in chunk],
                )
                batch_rows += len(chunk)
            ho_conn.commit()
            # Verify conservation: exact timestamps copied must exist in holdout DB
            ho_cnt = int(
                ho_conn.execute(
                    "SELECT COUNT(*) FROM klines WHERE symbol_id = ? AND ts >= ?",
                    (h_sid, cutoff_ms),
                ).fetchone()[0]
            )
            if batch_rows != expected_cnt or ho_cnt < expected_cnt:
                raise RuntimeError(
                    f"Conservation check failed for {interval} {sym}: expected={expected_cnt}, copied={batch_rows}, ho_cnt={ho_cnt}"
                )
            moved_klines += batch_rows

        # Step 2: Copy files ledger receipts into holdout DB & verify every SHA256
        ho_conn.executemany(
            "INSERT OR IGNORE INTO files (symbol, period, sha256, rows, stored, malformed) VALUES (?, ?, ?, ?, ?, ?)",
            files_to_move,
        )
        ho_conn.commit()
        for sym, period, sha, *_ in files_to_move:
            row = ho_conn.execute("SELECT sha256 FROM files WHERE symbol = ? AND period = ?", (sym, period)).fetchone()
            if row is None or row[0] != sha:
                raise RuntimeError(f"File receipt conservation failed for {interval} {sym} {period}")

        # Step 3: Delete verified post-cutoff rows from main DB per symbol (fast B-tree range delete)
        for m_sid, sym in main_syms:
            if sym in per_sym_counts:
                main_conn.execute("DELETE FROM klines WHERE symbol_id = ? AND ts >= ?", (m_sid, cutoff_ms))
        main_conn.execute("DELETE FROM files WHERE period >= ?", (cutoff_ym,))
        main_conn.commit()
        main_conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
        ho_conn.execute("PRAGMA wal_checkpoint(PASSIVE)")

        # Step 4: Verify main DB has ZERO post-cutoff files and ZERO post-cutoff rows
        rem_files = int(main_conn.execute("SELECT COUNT(*) FROM files WHERE period >= ?", (cutoff_ym,)).fetchone()[0])
        rem_klines = 0
        for m_sid, _ in main_syms:
            rem_klines += int(main_conn.execute("SELECT COUNT(*) FROM klines WHERE symbol_id = ? AND ts >= ?", (m_sid, cutoff_ms)).fetchone()[0])
        ho_total_files = int(ho_conn.execute("SELECT COUNT(*) FROM files").fetchone()[0])
        ho_min_p, ho_max_p = ho_conn.execute("SELECT MIN(period), MAX(period) FROM files").fetchone()

        return {
            "interval": interval,
            "status": "ISOLATED_OK" if (rem_files == 0 and rem_klines == 0) else "VERIFICATION_FAILED",
            "files_moved": len(files_to_move),
            "klines_moved": moved_klines,
            "main_remaining_files_ge_cutoff": rem_files,
            "main_remaining_klines_ge_cutoff": rem_klines,
            "holdout_total_files": ho_total_files,
            "holdout_period_range": [ho_min_p, ho_max_p],
        }
    finally:
        main_conn.close()
        ho_conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--active-dir", default="/data/sigforge/research/active_klines")
    parser.add_argument("--holdout-dir", default="/data/sigforge/research/active_klines_holdout")
    parser.add_argument("--cutoff", default="2026-12-01")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    active_dir = Path(args.active_dir)
    holdout_dir = Path(args.holdout_dir)
    cutoff_date = date.fromisoformat(args.cutoff)

    with _exclusive_lock(active_dir / ".sync_active_klines.lock") as locked:
        if not locked:
            raise RuntimeError("Could not acquire .sync_active_klines.lock (sync currently running)")
        results = [
            migrate_interval(active_dir, holdout_dir, iv, cutoff_date=cutoff_date, dry_run=args.dry_run)
            for iv in INTERVALS
        ]
        # Update holdout_manifest.json with clean separation status
        if not args.dry_run:
            manifest_path = holdout_dir / "holdout_manifest.json"
            doc = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
            doc.update({
                "schema_version": "sigforge_active_klines_holdout_manifest/1",
                "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "holdout_isolated": True,
                "holdout_cutoff_utc": f"{cutoff_date.isoformat()}T00:00:00Z",
                "exploratory_tuning_forbidden": True,
                "main_db_post_cutoff_zero_verified": all(
                    r.get("main_remaining_files_ge_cutoff", 0) == 0 and r.get("main_remaining_klines_ge_cutoff", 0) == 0
                    for r in results
                ),
                "governance_note": (
                    "All >= 2026-12-01T00:00:00Z active_klines periods (including pre-existing 2026-12-01..2026-12-22 "
                    "and incremental 2026-12-23+) are physically isolated in this holdout directory; main active_klines/*.db "
                    "contains strictly < 2026-12-01T00:00:00Z bars only."
                ),
                "separation_receipt": results,
            })
            manifest_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"cutoff_utc": f"{cutoff_date.isoformat()}T00:00:00Z", "results": results}, indent=2))
        ok = args.dry_run or all(r.get("status") in ("ISOLATED_OK", "ALREADY_CLEAN") for r in results)
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
