"""T3-A — storage lifecycle registry / capacity observability tests."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.persistence.storage_lifecycle import (
    STORAGE_REGISTRY,
    archive_and_trim,
    run_storage_maintenance,
    storage_snapshot,
    trim_market_cache_expired,
)


def _by_name(name: str):
    return next(s for s in STORAGE_REGISTRY if s.name == name)


def test_registry_governed_vs_deferred() -> None:
    governed = {s.name for s in STORAGE_REGISTRY if s.governed}
    assert governed == {"decision_ledger", "evaluation", "market_cache"}
    deferred = {s.name for s in STORAGE_REGISTRY if not s.governed}
    assert {
        "execution_truth",
        "submission_ledger",
        "event_store",
        "forecasts",
        "regime_labels",
    } <= deferred
    assert all(s.reason for s in STORAGE_REGISTRY if not s.governed)


def _seed_decision_ledger(tmp_path: Path, rows: list[tuple[str, str]]) -> Path:
    db = tmp_path / "sigforge_decision_ledger.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE decision_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " correlation_id TEXT NOT NULL, stage TEXT NOT NULL, ref_id TEXT,"
            " payload TEXT NOT NULL, created_at TEXT NOT NULL, event_id TEXT)"
        )
        for i, (corr, created) in enumerate(rows):
            conn.execute(
                "INSERT INTO decision_ledger (correlation_id, stage, payload, created_at)"
                " VALUES (?, 'stage', '{}', ?)",
                (corr, created),
            )
    return db


def test_storage_snapshot_reports_size_and_rows(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    _seed_decision_ledger(
        tmp_path,
        [("a", (now - timedelta(days=400)).isoformat()), ("b", now.isoformat())],
    )
    snap = {s["name"]: s for s in storage_snapshot(tmp_path)}
    dl = snap["decision_ledger"]
    assert dl["exists"] is True
    assert dl["size_bytes"] > 0
    assert dl["row_count"] == 2
    assert dl["governed"] is True
    assert snap["execution_truth"]["governed"] is False
    assert snap["submission_ledger"]["governed"] is False


def test_archive_and_trim_keeps_recent_and_archives_old(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=400)).isoformat()
    recent = now.isoformat()
    db = _seed_decision_ledger(tmp_path, [("old-1", old), ("new-1", recent)])
    cutoff = now - timedelta(days=365)
    res = archive_and_trim(
        _by_name("decision_ledger"),
        tmp_path,
        tmp_path / "archive",
        cutoff=cutoff,
        now=now,
    )
    assert res["archived"] == 1
    assert res["deleted"] == 1
    with sqlite3.connect(db) as conn:
        remaining = conn.execute("SELECT correlation_id FROM decision_ledger").fetchall()
    assert [r[0] for r in remaining] == ["new-1"]
    archive = Path(res["archive_path"])
    assert archive.is_file()
    with sqlite3.connect(archive) as conn:
        archived_rows = conn.execute(
            "SELECT correlation_id FROM decision_ledger"
        ).fetchall()
    assert [r[0] for r in archived_rows] == ["old-1"]


def test_archive_failure_never_deletes_live_rows(tmp_path: Path, monkeypatch) -> None:
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=400)).isoformat()
    db = _seed_decision_ledger(tmp_path, [("old-1", old)])

    def _boom(*args, **kwargs):
        raise RuntimeError("archive disk failure")

    monkeypatch.setattr(
        "sigforge.persistence.storage_lifecycle._copy_rows_generic", _boom
    )
    with pytest.raises(RuntimeError, match="archive disk failure"):
        archive_and_trim(
            _by_name("decision_ledger"),
            tmp_path,
            tmp_path / "archive",
            cutoff=now - timedelta(days=365),
            now=now,
        )
    with sqlite3.connect(db) as conn:
        remaining = conn.execute("SELECT COUNT(*) FROM decision_ledger").fetchone()
    assert remaining[0] == 1  # nothing deleted on archive failure


def test_market_cache_trims_only_expired(tmp_path: Path) -> None:
    db = tmp_path / "sigforge_market_cache.db"
    now = datetime.now(timezone.utc)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE market_data_cache (cache_key TEXT PRIMARY KEY,"
            " payload TEXT, expires_at REAL)"
        )
        conn.executemany(
            "INSERT INTO market_data_cache (cache_key, payload, expires_at) VALUES (?,?,?)",
            [
                ("expired", "x", (now - timedelta(seconds=1)).timestamp()),
                ("future", "y", (now + timedelta(hours=1)).timestamp()),
            ],
        )
    res = trim_market_cache_expired(tmp_path, now=now)
    assert res["deleted_expired"] == 1
    with sqlite3.connect(db) as conn:
        keys = [r[0] for r in conn.execute("SELECT cache_key FROM market_data_cache")]
    assert keys == ["future"]


def test_maintenance_isolates_per_store_errors(tmp_path: Path, monkeypatch) -> None:
    now = datetime.now(timezone.utc)
    _seed_decision_ledger(tmp_path, [("a", now.isoformat())])
    with sqlite3.connect(tmp_path / "sigforge_market_cache.db") as conn:
        conn.execute(
            "CREATE TABLE market_data_cache (cache_key TEXT PRIMARY KEY,"
            " payload TEXT, expires_at REAL)"
        )
        conn.execute(
            "INSERT INTO market_data_cache (cache_key, payload, expires_at)"
            " VALUES ('k', 'x', ?)",
            ((now + timedelta(hours=1)).timestamp(),),
        )

    from sigforge.persistence import storage_lifecycle as sl

    _orig_archive = sl.archive_and_trim

    def _eval_only(store, data_dir, archive_root, *, cutoff, now=None):
        if store.name == "evaluation":
            raise RuntimeError("eval store down")
        return _orig_archive(store, data_dir, archive_root, cutoff=cutoff, now=now)

    monkeypatch.setattr(sl, "archive_and_trim", _eval_only)
    report = run_storage_maintenance(tmp_path, tmp_path / "archive", now=now)
    by_store = {r["store"]: r for r in report}
    # decision_ledger archived+trimmed successfully (no old rows -> archived 0)
    assert "error" not in by_store["decision_ledger"]
    # evaluation store error isolated (recorded, does not abort others)
    assert "error" in by_store["evaluation"]
    # market cache handled
    assert "deleted_expired" in by_store["market_cache"]
    # non-governed all skipped with reasons
    assert by_store["execution_truth"]["skipped"] is True
    assert by_store["event_store"]["skipped"] is True
