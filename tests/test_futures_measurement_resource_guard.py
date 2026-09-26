"""Pre-order local-resource guard (HG-1 Attempt #3 hardening).

Attempt #3 filled its entry and then died with SQLITE_FULL because the host temp volume was
full.  The guard must therefore reject an obviously unusable local environment BEFORE any
entry order: temp-volume free space, temp-volume writability, store-directory writability and
the store's SQLite health.  Each failure is fail-closed and typed.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sigforge.application.futures_measurement_resource_guard import (
    DEFAULT_MIN_FREE_BYTES,
    REASON_LOCAL_RESOURCE_UNAVAILABLE,
    LocalResourceGuardError,
    guard_local_resources,
)


def _healthy_store(tmp_path: Path) -> Path:
    store = tmp_path / "bbo.db"
    with sqlite3.connect(store) as conn:
        conn.execute("CREATE TABLE arrival_bbo_observations (observation_id TEXT PRIMARY KEY)")
    return store


def test_healthy_local_resources_pass_and_report_values(tmp_path):
    store = _healthy_store(tmp_path)
    report = guard_local_resources(store_path=store)
    assert report.temp_free_bytes >= report.min_free_bytes == DEFAULT_MIN_FREE_BYTES
    assert report.store_checked is True
    assert report.store_quick_check == "ok"
    assert report.store_dir_writable is True
    payload = report.to_payload()
    assert payload["store_path"].endswith("bbo.db")
    assert payload["temp_probe_bytes"] > 0
    # the probes are cleaned up
    assert not list(tmp_path.glob(".sigforge-resource-probe*"))
    assert not list(Path(report.temp_dir).glob(".sigforge-resource-probe*"))


def test_missing_store_is_allowed_but_reported_unchecked(tmp_path):
    report = guard_local_resources(store_path=tmp_path / "not-created-yet.db")
    assert report.store_checked is False
    assert report.store_quick_check == "ABSENT"


def test_low_temp_volume_fails_closed(tmp_path):
    store = _healthy_store(tmp_path)
    with pytest.raises(LocalResourceGuardError) as exc:
        guard_local_resources(store_path=store, min_free_bytes=10**18)
    assert f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:TEMP_VOLUME_LOW" in str(exc.value)


def test_unusable_temp_volume_fails_closed(tmp_path):
    store = _healthy_store(tmp_path)
    not_a_dir = tmp_path / "temp-is-a-file"
    not_a_dir.write_text("x", encoding="utf-8")
    with pytest.raises(LocalResourceGuardError) as exc:
        guard_local_resources(store_path=store, temp_dir=not_a_dir)
    assert REASON_LOCAL_RESOURCE_UNAVAILABLE in str(exc.value)
    assert "TEMP_VOLUME" in str(exc.value)


def test_unwritable_store_directory_fails_closed(tmp_path):
    blocker = tmp_path / "store-dir-is-a-file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(LocalResourceGuardError) as exc:
        guard_local_resources(store_path=blocker / "bbo.db")
    assert f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:STORE_NOT_WRITABLE" in str(exc.value)


def test_unhealthy_store_fails_closed(tmp_path):
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"this is not a sqlite database" * 8)
    with pytest.raises(LocalResourceGuardError) as exc:
        guard_local_resources(store_path=broken)
    assert f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:STORE_INTEGRITY" in str(exc.value)


def test_guard_uses_the_real_temp_volume_by_default():
    report = guard_local_resources(store_path="data/orderbook_timeseries.db")
    assert report.temp_dir
    assert report.store_quick_check == "ok"
