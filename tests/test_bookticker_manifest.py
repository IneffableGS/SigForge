"""Task 4: per-UTC-day SHA-256 manifest; immutable once sealed."""

from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.layer1_data.sources.bookticker.manifest import (
    build_day_manifest,
    day_manifest_path,
    load_day_manifest,
)
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
)


DAY = datetime(2026, 8, 21, tzinfo=timezone.utc)


def _seed(root: Path, day=DAY, symbol: str = "BTCUSDT") -> None:
    raw = raw_jsonl_path(root, day, symbol)
    csv = normalized_csv_path(root, day, symbol)
    raw.parent.mkdir(parents=True, exist_ok=True)
    csv.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw, "wt", encoding="utf-8") as f:
        f.write('{"u":1}\n{"u":2}\n')
    with gzip.open(csv, "wt", encoding="utf-8") as f:
        f.write(
            "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
            "BTCUSDT,1000,1000,1,2,1.9,1\n"
        )


def test_manifest_roundtrip_and_seal_immutability(tmp_path) -> None:
    _seed(tmp_path)
    m = build_day_manifest(
        root=tmp_path, day=DAY, symbols=["BTCUSDT"],
        run_id="run-1", collector_version="0.1.0",
    )
    assert m["manifest_id"]
    assert m["symbols"] == ["BTCUSDT"]
    assert "sha256" in m["files"]["BTCUSDT"]["raw"]
    assert "sha256" in m["files"]["BTCUSDT"]["csv"]
    loaded = load_day_manifest(tmp_path, DAY)
    assert loaded["manifest_id"] == m["manifest_id"]
    with pytest.raises(FileExistsError):
        build_day_manifest(
            root=tmp_path, day=DAY, symbols=["BTCUSDT"],
            run_id="run-2", collector_version="0.1.0",
        )


def test_manifest_tamper_detected(tmp_path) -> None:
    _seed(tmp_path)
    build_day_manifest(
        root=tmp_path, day=DAY, symbols=["BTCUSDT"],
        run_id="r", collector_version="v",
    )
    p = day_manifest_path(tmp_path, DAY)
    m = json.loads(p.read_text(encoding="utf-8"))
    m["files"]["BTCUSDT"]["raw"]["sha256"] = "0" * 64
    p.write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        load_day_manifest(tmp_path, DAY)


def test_manifest_missing_file_fails_closed(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        build_day_manifest(
            root=tmp_path, day=DAY, symbols=["BTCUSDT"],
            run_id="r", collector_version="v",
        )
