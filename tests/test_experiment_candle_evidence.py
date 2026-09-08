# tests/test_experiment_candle_evidence.py
from __future__ import annotations

import json

import pytest

from sigforge.experiments.candle_evidence import (
    APPROVAL_NOT_APPLICABLE,
    CandleEvidenceLedger,
    DuplicateCandleError,
    KIND,
    LedgerCorruptionError,
    LedgerWriteError,
    RESULT_HOLD,
    STATUS_COMPLETED,
    candle_id,
)


def _record(candle: str) -> dict:
    return {
        "kind": KIND,
        "candle_id": candle,
        "symbol": "SOLUSDT",
        "timeframe": "5m",
        "open_time_ms": 1788799200000,
        "close_time_ms": 1788799500000,
        "observed_at_ms": 1788799732000,
        "result": RESULT_HOLD,
        "reason": "no new cross",
        "processing_status": STATUS_COMPLETED,
        "approval_status": APPROVAL_NOT_APPLICABLE,
        "created_at_utc": "2026-09-07T16:48:52+00:00",
    }


def test_candle_id_uses_symbol_timeframe_close_time() -> None:
    assert candle_id("SOLUSDT", "5m", 1788799500000) == "SOLUSDT|5m|1788799500000"
    assert candle_id("SOLUSDT", "5m", 1788799500000) != candle_id("SOLUSDT", "5m", 1788799800000)


def test_ledger_append_then_is_processed(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    record = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    ledger.append(record)
    assert ledger.is_processed(record["candle_id"]) is True
    assert ledger.evidence_for(record["candle_id"]) == record


def test_ledger_rejects_duplicate_candle(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    record = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    ledger.append(record)
    with pytest.raises(DuplicateCandleError):
        ledger.append(record)


def test_latest_processed_close_ms(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    assert ledger.latest_processed_close_ms() is None
    first = _record(candle_id("SOLUSDT", "5m", 1788799500000))
    second = _record(candle_id("SOLUSDT", "5m", 1788799800000))
    second["close_time_ms"] = 1788799800000
    second["open_time_ms"] = 1788799500000
    ledger.append(first)
    ledger.append(second)
    assert ledger.latest_processed_close_ms() == 1788799800000


def test_restart_reloads_ledger_and_prevents_duplicate(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    CandleEvidenceLedger(path).append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    ledger = CandleEvidenceLedger(path)
    assert ledger.is_processed("SOLUSDT|5m|1788799500000") is True
    with pytest.raises(DuplicateCandleError):
        ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))


def test_missing_ledger_is_normal_initialization(tmp_path) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")
    assert ledger.is_processed("SOLUSDT|5m|1788799500000") is False
    assert ledger.evidence_for("SOLUSDT|5m|1788799500000") is None
    assert ledger.latest_processed_close_ms() is None


def test_file_is_append_only_jsonl(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["candle_id"] == "SOLUSDT|5m|1788799500000"


def test_truncated_final_line_fails_closed_and_is_not_deleted(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"candle_id": "SOLUSDT|5m|1788799800000", "close_time_ms": 17887')
    original = path.read_text(encoding="utf-8")
    with pytest.raises(LedgerCorruptionError):
        ledger.is_processed("SOLUSDT|5m|1788799800000")
    assert path.read_text(encoding="utf-8") == original


def test_corrupt_json_line_fails_closed_and_is_not_deleted(tmp_path) -> None:
    path = tmp_path / "candle_evidence.jsonl"
    ledger = CandleEvidenceLedger(path)
    ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
    with path.open("a", encoding="utf-8") as handle:
        handle.write("this is not json\n")
    original = path.read_text(encoding="utf-8")
    with pytest.raises(LedgerCorruptionError):
        ledger.evidence_for("SOLUSDT|5m|1788799500000")
    assert path.read_text(encoding="utf-8") == original


def test_append_write_failure_raises_ledger_write_error(tmp_path, monkeypatch) -> None:
    ledger = CandleEvidenceLedger(tmp_path / "candle_evidence.jsonl")

    def _failing_fsync(fd):
        raise OSError("disk full")

    monkeypatch.setattr("os.fsync", _failing_fsync)
    with pytest.raises(LedgerWriteError):
        ledger.append(_record(candle_id("SOLUSDT", "5m", 1788799500000)))
