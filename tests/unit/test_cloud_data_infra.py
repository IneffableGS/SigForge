"""Unit tests for cloud data infrastructure (D1 data_dir resolution, D2 holdout/missing logic, D6 backup/restore)."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from sigforge.api.binance_market_contracts import load_universe_tiers
from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, IndexMonth, IndexRule, write_index_contract

ROOT = Path(__file__).resolve().parents[2]


def _load_script_module(rel_path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_load_universe_tiers_prefers_explicit_data_dir(tmp_path: Path) -> None:
    """D1: load_universe_tiers resolves <data_dir>/universe/binance_index20_v1.json directly."""
    data_dir = tmp_path / "formal_research"
    month = IndexMonth(
        month="2026-12",
        members=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        core=("BTCUSDT", "ETHUSDT"),
        watch=(),
        collection=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        ranks={"BTCUSDT": 1, "ETHUSDT": 2, "SOLUSDT": 3},
        flags=(),
    )
    write_index_contract(
        data_dir / CONTRACT_RELPATH,
        [month],
        IndexRule(),
        generated_at="2026-12-25T00:00:00+00:00",
        sources={"test": True},
    )
    cfg = load_universe_tiers(data_dir=data_dir, now=datetime(2026, 12, 25, tzinfo=timezone.utc))
    assert cfg.default_ticker_symbols == ("BTCUSDT", "ETHUSDT")
    assert cfg.tier6_symbols == frozenset({"BTCUSDT", "ETHUSDT"})
    assert cfg.tier5_symbols == frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT"})
    assert "index:binance_index20_v1:2026-12" in cfg.source


def test_sync_active_klines_holdout_and_missing_ledger_logic() -> None:
    """D2: holdout cutoff routing and late-archive retry vs confirmed old-404 skipping."""
    mod = _load_script_module("scripts/research/sync_active_klines.py", "sync_active_klines_test")
    cutoff = date(2026, 12, 1)
    assert mod._period_is_holdout("2026-11", cutoff) is False
    assert mod._period_is_holdout("2026-11-30", cutoff) is False
    assert mod._period_is_holdout("2026-12", cutoff) is True
    assert mod._period_is_holdout("2026-12-01", cutoff) is True
    assert mod._period_is_holdout("2026-12-24", cutoff) is True

    yesterday = date(2026, 12, 24)
    # Old confirmed 404 (2019-09) with >=2 attempts is skipped
    assert mod._should_skip_missing("2019-09", ("2026-12-25T00:00:00+00:00", 2), yesterday=yesterday, recheck_missing_days=7) is True
    # First attempt of old 404 still gets 1 confirmation check
    assert mod._should_skip_missing("2019-09", ("2026-12-25T00:00:00+00:00", 1), yesterday=yesterday, recheck_missing_days=7) is False
    # Recent missing archive (<7d) is always retried for late publication
    assert mod._should_skip_missing("2026-12-23", ("2026-12-25T00:00:00+00:00", 5), yesterday=yesterday, recheck_missing_days=7) is False


def test_cloud_backup_wal_consistent_and_isolated_restore(tmp_path: Path) -> None:
    """D6: SQLite Online Backup API captures WAL-committed rows and passes isolated restore verification."""
    mod = _load_script_module("scripts/ops/backup_sigforge_cloud.py", "backup_sigforge_cloud_test")
    repo_dir = tmp_path / "repo"
    data_dir = tmp_path / "data"
    backup_dir = tmp_path / "backups"
    (repo_dir / "docs" / "governance").mkdir(parents=True)
    (repo_dir / "config" / "research").mkdir(parents=True)
    (data_dir / "research" / "cs_mapt_workbench" / "drafts").mkdir(parents=True)
    (data_dir / "active_klines").mkdir(parents=True)

    # Create WAL-mode SQLite DB with uncommitted-to-main-file WAL data
    db_path = data_dir / "sigforge.db"
    conn = sqlite3.connect(db_path.as_posix())
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO items VALUES (1, 'wal_row')")
    conn.commit()
    try:
        (data_dir / "active_klines" / "sync_report.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        (data_dir / "research" / "cs_mapt_workbench" / "drafts" / "d1.json").write_text(json.dumps({"draft": 1}), encoding="utf-8")

        bk = mod.create_backup(
            repo_dir=repo_dir,
            data_dir=data_dir,
            backup_dir=backup_dir,
            include_env=False,
            retain=3,
            min_free_gb=0.01,
        )
        assert bk["status"] == "OK"
        assert bk["sqlite_count"] == 1
        assert bk["sqlite_all_integrity_ok"] is True

        rest = mod.verify_isolated_restore(Path(bk["archive_path"]))
        assert rest["status"] == "RESTORE_VERIFIED_OK"
        assert rest["archive_sha256_match"] is True
        assert rest["sqlite_all_ok"] is True
        assert rest["live_services_touched"] is False
        assert rest["live_data_overwritten"] is False
    finally:
        conn.close()
