"""Sprint 2A: SignalStore vs SignalBridge file-layout contract.

Isolated profile data dirs keep the two stores in distinct files; the default
repo data dir intentionally shares one file (both stores' tables coexist).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.factory import (
    _resolve_signal_bridge_path,
    signal_store_path,
)
from sigforge.core.config.settings import ExecutionFreqtradeSettings
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.persistence.signal_store import SignalStore


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        execution=SimpleNamespace(freqtrade=ExecutionFreqtradeSettings())
    )


def _tables(db: Path) -> set[str]:
    con = sqlite3.connect(db)
    try:
        return {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    finally:
        con.close()


def test_profile_data_dir_keeps_stores_in_distinct_files(tmp_path) -> None:
    data_dir = tmp_path / "profile"
    store_db = signal_store_path(data_dir)
    bridge_db = _resolve_signal_bridge_path(_settings(), data_dir)

    assert store_db != bridge_db
    SignalStore(store_db)
    SignalBridge(bridge_db)

    assert "analysis_signals" in _tables(store_db)
    assert "signal_intents" not in _tables(store_db)
    assert "signal_intents" in _tables(bridge_db)
    assert "analysis_signals" not in _tables(bridge_db)


def test_default_data_dir_shares_file_by_design() -> None:
    data_dir = Path("data")
    store_db = signal_store_path(data_dir)
    bridge_db = _resolve_signal_bridge_path(_settings(), data_dir)
    assert store_db == bridge_db == Path("data/sigforge_signals.db")
