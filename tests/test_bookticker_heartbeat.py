"""Collector heartbeat/liveness observability.

The heartbeat is the authoritative liveness signal for a running collector:
operators must NEVER infer "stalled" from external file sizes (gzip buffers may
not be visible until close). The heartbeat carries process-side stats and
per-symbol file sizes so a 0-byte external stat is not misread as a stall.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.heartbeat import (
    heartbeat_path,
    write_heartbeat,
)


def test_heartbeat_path_under_root() -> None:
    assert heartbeat_path("root") == Path("root") / "heartbeat.json"


def test_write_heartbeat_atomic_and_replaceable(tmp_path) -> None:
    path = heartbeat_path(tmp_path)
    hb = write_heartbeat(
        root=tmp_path,
        pid=123,
        start_ts="2026-08-22T00:00:00+00:00",
        ts="2026-08-22T00:00:05+00:00",
        messages_seen=100,
        malformed=0,
        duplicates=0,
        u_skip_count=3,
        reconnect_attempts=0,
        active_day="2026-08-22",
        symbols=["BTC/USDT"],
        file_sizes={"BTC/USDT": {"raw_bytes": 512, "csv_bytes": 128}},
        running=True,
        collector_version="0.1.0",
    )
    assert hb["running"] is True
    assert hb["messages_seen"] == 100
    assert json.loads(path.read_text(encoding="utf-8"))["running"] is True
    # atomic write leaves no tmp residue
    assert not list(tmp_path.glob("heartbeat.json.tmp"))
    # second write replaces (no FileExistsError, monotonic liveness)
    write_heartbeat(
        root=tmp_path,
        pid=123,
        start_ts="2026-08-22T00:00:00+00:00",
        ts="2026-08-22T00:00:10+00:00",
        messages_seen=200,
        malformed=0,
        duplicates=0,
        u_skip_count=3,
        reconnect_attempts=1,
        active_day="2026-08-22",
        symbols=["BTC/USDT"],
        file_sizes={"BTC/USDT": {"raw_bytes": 1024, "csv_bytes": 256}},
        running=True,
        collector_version="0.1.0",
    )
    updated = json.loads(path.read_text(encoding="utf-8"))
    assert updated["messages_seen"] == 200
    assert updated["reconnect_attempts"] == 1


def test_final_heartbeat_running_false(tmp_path) -> None:
    """Graceful exit writes a final heartbeat with running=false + summary."""
    write_heartbeat(
        root=tmp_path,
        pid=1,
        start_ts="t",
        ts="t",
        messages_seen=4321,
        malformed=2,
        duplicates=1,
        u_skip_count=0,
        reconnect_attempts=3,
        active_day="2026-08-22",
        symbols=["BTC/USDT"],
        file_sizes={},
        running=False,
        collector_version="0.1.0",
    )
    hb = json.loads(heartbeat_path(tmp_path).read_text(encoding="utf-8"))
    assert hb["running"] is False
    assert hb["messages_seen"] == 4321
    assert hb["reconnect_attempts"] == 3
