"""Task 8: spike audit reuses the book_ticker_acquisition chain end-to-end."""

from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.bookticker_spike_audit import (
    run_spike_audit,
    spike_fingerprint,
)
from sigforge.layer1_data.sources.bookticker.manifest import (
    build_day_manifest,
    day_manifest_path,
)
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
)


START = datetime(2026, 8, 21, tzinfo=timezone.utc)
END = datetime(2026, 8, 22, tzinfo=timezone.utc)
HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _seed_day(root: Path, day: datetime, symbol: str = "BTCUSDT") -> None:
    raw = raw_jsonl_path(root, day, symbol)
    csv = normalized_csv_path(root, day, symbol)
    raw.parent.mkdir(parents=True, exist_ok=True)
    csv.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw, "wt", encoding="utf-8") as f:
        for i in range(3):
            f.write(json.dumps({"u": i + 1}) + "\n")
    start_ms = int(day.timestamp() * 1000)
    with gzip.open(csv, "wt", encoding="utf-8") as f:
        f.write(HEADER)
        ts = start_ms
        while ts < start_ms + 86_400_000:
            f.write(f"{symbol},{ts * 1000},{ts * 1000},1,100.1,100.0,1\n")
            ts += 30_000
    build_day_manifest(
        root=root,
        day=day,
        symbols=[symbol],
        run_id="test-fixture",
        collector_version="test",
    )


def test_spike_audit_end_to_end(tmp_path) -> None:
    _seed_day(tmp_path, START)
    _seed_day(tmp_path, END)

    out = run_spike_audit(
        root=tmp_path,
        store_path=tmp_path / "spike.db",
        symbols=["BTC/USDT"],
        start_day=START,
        end_day=END,
        snapshot_dir=tmp_path / "snap",
    )

    assert out["verdict"] == "PASS"
    assert out["fail_reasons"] == []
    assert out["coverage"]["overall"]["verdict"] == "PASS"
    assert out["venue_verified"] is True
    assert out["alignment"]["total"] > 0
    assert out["alignment"]["aligned"] == out["alignment"]["total"]
    assert out["snapshot"]["label"] == "spike-7d-engineering-only"
    assert "l1_book_ticker" in out["snapshot"]["datasets"]
    assert "sol_1h_klines" not in out["snapshot"]["datasets"]


def test_spike_audit_fails_closed_on_missing_day(tmp_path) -> None:
    _seed_day(tmp_path, START)

    out = run_spike_audit(
        root=tmp_path,
        store_path=tmp_path / "spike.db",
        symbols=["BTC/USDT"],
        start_day=START,
        end_day=END,
        snapshot_dir=tmp_path / "snap",
    )

    assert out["verdict"] == "FAIL"
    assert any("MISSING_DAY_MANIFEST" in r for r in out["fail_reasons"])
    assert "snapshot" not in out


def test_spike_audit_fails_closed_on_tampered_manifest(tmp_path) -> None:
    _seed_day(tmp_path, START)
    _seed_day(tmp_path, END)
    p = day_manifest_path(tmp_path, START)
    m = json.loads(p.read_text(encoding="utf-8"))
    m["files"]["BTCUSDT"]["raw"]["sha256"] = "0" * 64
    p.write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")

    out = run_spike_audit(
        root=tmp_path,
        store_path=tmp_path / "spike.db",
        symbols=["BTC/USDT"],
        start_day=START,
        end_day=END,
        snapshot_dir=tmp_path / "snap",
    )

    assert out["verdict"] == "FAIL"
    assert any("TAMPERED_DAY_MANIFEST" in r for r in out["fail_reasons"])


def test_spike_fingerprint_changes_with_data() -> None:
    a = [{"manifest_id": "1", "day": "2026-08-21"}]
    b = [{"manifest_id": "2", "day": "2026-08-21"}]
    assert spike_fingerprint(a) != spike_fingerprint(b)
