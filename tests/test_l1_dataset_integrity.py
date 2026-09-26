"""Underlying-byte verification for sealed days (C-L1-08 / Q-05 / A4)."""

from __future__ import annotations

import gzip
from datetime import datetime, timezone

from sigforge.application.l1_dataset_integrity import (
    REASON_BYTE_MISMATCH,
    verify_day_dataset_bytes,
)
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
)

DAY = datetime(2026, 9, 26, tzinfo=timezone.utc)
SYMBOL = "SOLUSDT"


def _seal_day(root) -> None:
    raw = raw_jsonl_path(root, DAY, SYMBOL)
    csv = normalized_csv_path(root, DAY, SYMBOL)
    raw.parent.mkdir(parents=True, exist_ok=True)
    csv.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw, "wt", encoding="utf-8") as handle:
        handle.write('{"s": "SOLUSDT", "E": 1}\n')
    with gzip.open(csv, "wt", encoding="utf-8") as handle:
        handle.write("symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n")
    build_day_manifest(
        root=root,
        day=DAY,
        symbols=[SYMBOL],
        run_id="run-1",
        collector_version="0.1.0",
    )


def test_sealed_day_verifies_against_its_own_bytes(tmp_path) -> None:
    _seal_day(tmp_path)
    ok, reasons = verify_day_dataset_bytes(root=tmp_path, day=DAY)
    assert ok is True
    assert reasons == ()


def test_replaced_underlying_file_is_detected(tmp_path) -> None:
    """A4: the manifest is unchanged, the data file is not -- must be detected."""
    _seal_day(tmp_path)
    raw = raw_jsonl_path(tmp_path, DAY, SYMBOL)
    with gzip.open(raw, "wt", encoding="utf-8") as handle:
        handle.write('{"s": "SOLUSDT", "E": 999}\n')  # tampered content

    ok, reasons = verify_day_dataset_bytes(root=tmp_path, day=DAY)
    assert ok is False
    assert any(r.startswith(REASON_BYTE_MISMATCH) for r in reasons)


def test_deleted_underlying_file_is_detected(tmp_path) -> None:
    _seal_day(tmp_path)
    normalized_csv_path(tmp_path, DAY, SYMBOL).unlink()
    ok, reasons = verify_day_dataset_bytes(root=tmp_path, day=DAY)
    assert ok is False
    assert any("DAY_DATA_FILE_MISSING" in r for r in reasons)
