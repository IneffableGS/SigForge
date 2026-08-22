"""Root status: sealed/partial day classification + heartbeat freshness."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.heartbeat import write_heartbeat
from sigforge.layer1_data.sources.bookticker.status import root_status


DAY = datetime(2026, 8, 21, tzinfo=timezone.utc)
NOW = datetime(2026, 8, 21, tzinfo=timezone.utc).timestamp() * 1000


def _seed_sealed_day(root: Path) -> None:
    from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest
    from sigforge.layer1_data.sources.bookticker.worm import (
        normalized_csv_path,
        raw_jsonl_path,
    )

    for symbol in ("BTCUSDT", "ETHUSDT"):
        raw = raw_jsonl_path(root, DAY, symbol)
        csv = normalized_csv_path(root, DAY, symbol)
        raw.parent.mkdir(parents=True, exist_ok=True)
        csv.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text('{"u":1}\n', encoding="utf-8")
        csv.write_text(
            "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
            f"{symbol},1000,1000,1,2,1.9,1\n",
            encoding="utf-8",
        )
    build_day_manifest(
        root=root,
        day=DAY,
        symbols=["BTCUSDT", "ETHUSDT"],
        run_id="r",
        collector_version="v",
    )


def _seed_partial_day(root: Path) -> None:
    from sigforge.layer1_data.sources.bookticker.worm import raw_jsonl_path

    raw = raw_jsonl_path(root, DAY, "BTCUSDT")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text('{"u":1}\n', encoding="utf-8")


def _fresh_heartbeat(root: Path, *, running: bool = True) -> None:
    write_heartbeat(
        root=root,
        pid=1,
        start_ts="2026-08-21T00:00:00+00:00",
        ts="2026-08-21T00:00:05+00:00",
        messages_seen=10,
        malformed=0,
        duplicates=0,
        u_skip_count=0,
        reconnect_attempts=0,
        active_day="2026-08-21",
        symbols=["BTC/USDT"],
        file_sizes={},
        running=running,
        collector_version="v",
    )


def _stale_heartbeat(root: Path) -> None:
    write_heartbeat(
        root=root,
        pid=1,
        start_ts="2026-08-20T00:00:00+00:00",
        ts="2026-08-20T00:00:05+00:00",
        messages_seen=10,
        malformed=0,
        duplicates=0,
        u_skip_count=0,
        reconnect_attempts=0,
        active_day="2026-08-20",
        symbols=["BTC/USDT"],
        file_sizes={},
        running=True,
        collector_version="v",
    )


def test_sealed_day_with_fresh_heartbeat_is_running(tmp_path) -> None:
    _seed_sealed_day(tmp_path)
    _fresh_heartbeat(tmp_path)
    st = root_status(root=tmp_path, now_ms=NOW)
    assert st["heartbeat"]["state"] == "RUNNING"
    assert st["days"]["2026-08-21"]["sealed"] is True
    assert st["days"]["2026-08-21"]["symbols_present"] == 2
    assert st["verdict"] == "RUNNING"


def test_stale_running_heartbeat_is_stale(tmp_path) -> None:
    _seed_sealed_day(tmp_path)
    _stale_heartbeat(tmp_path)
    st = root_status(root=tmp_path, now_ms=NOW)
    assert st["heartbeat"]["state"] == "STALE"
    assert st["verdict"] == "STALE"


def test_partial_day_cannot_resume_in_place(tmp_path) -> None:
    _seed_partial_day(tmp_path)
    st = root_status(root=tmp_path, now_ms=NOW)
    assert st["heartbeat"]["state"] == "NOT_RUNNING"
    day = st["days"]["2026-08-21"]
    assert day["sealed"] is False
    assert day["symbols_present"] == 1
    assert day["resume_in_place"] is False
    assert st["verdict"] == "PARTIAL_DAY_PRESENT"


def test_empty_root_reports_no_days_and_not_running(tmp_path) -> None:
    st = root_status(root=tmp_path, now_ms=NOW)
    assert st["heartbeat"]["state"] == "NOT_RUNNING"
    assert st["days"] == {}
    assert st["verdict"] == "EMPTY"
