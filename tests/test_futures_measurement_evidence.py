"""Append-only measurement evidence (HG-1 Attempt #2 capability B).

The record is the durable trace of one bounded real measurement: declaration identity,
authorization, account scope, venue truth of both legs, the arrival-BBO binding per leg,
funding/flat/sample status and timestamps.  It is append-only and a write failure is a
hard failure - an unrecorded real execution is never reported as success.

No network, no order endpoint, no EconomicSample certification.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from sigforge.application.futures_measurement_evidence import (
    EVIDENCE_VERSION,
    FuturesMeasurementEvidenceError,
    append_jsonl_record,
    bbo_leg_evidence,
    measurement_evidence_record,
    persist_evidence,
)


class _Scope:
    declaration_path = "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/r3.json"
    declaration_fingerprint = "40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705"
    declaration_approved_at_utc = "2026-09-25T14:45:00Z"
    research_unit_ref = "BM-EDGE-FUTURES-ROUNDTRIP-1"
    lock_sha256 = "186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035"
    research_unit_identity_sha256 = "7385dcc3c3d6e3df02d7d845232396151f038ed2d49f9b4b08cbe5a48a9308df"
    dataset_identity_fingerprint = "6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d"
    mapping_fingerprint = "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
    procedure_identity = "47e217b38fdaad3450b1496459ced6239007adb64fbbda5780c1bd2ed46c541b"
    authorization_id = "HG-1-SOLUSDT-1"
    attempt_cap = 1
    valid_sample_target = 1
    maximum_concurrent_open_measurement = 1
    symbol = "SOLUSDT"
    measurement_direction = "LONG"
    maximum_notional = Decimal("50")
    maximum_capital = Decimal("50")
    window_start = "2026-09-25T14:50:29+00:00"
    window_end = "2026-09-26T14:50:29+00:00"


class _Observation:
    observation_id = "obs-1"
    symbol = "SOLUSDT"
    source = "REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker"
    source_class = "MARKET_DATA"
    observed_at_utc = "2026-09-25T15:11:31.947000Z"
    received_at_utc = "2026-09-25T15:11:46.600160Z"
    bid = Decimal("120.5500")
    ask = Decimal("120.5600")


class _Store:
    def __init__(self, rows=()):
        self._rows = list(rows)

    def iter_all(self):
        return tuple(self._rows)


class _Fill:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _entry_bbo_leg() -> dict:
    return bbo_leg_evidence(
        _Store([_Observation()]),
        leg_role="ENTRY",
        fill=_Fill(
            fill_id="2",
            symbol="SOLUSDT",
            arrival_bbo_observation_id="obs-1",
            local_timestamp="2026-09-25T15:11:46.900000Z",
            arrival_slippage_usdt=Decimal("0.01"),
        ),
    )


def _record() -> dict:
    return measurement_evidence_record(
        scope=_Scope(),
        account_scope="FUT-ACCT-SCOPE-1",
        attempt_id="HG1-E-1790349105000",
        entry_leg={
            "payload": {"side": "BUY"},
            "ack_raw": {"orderId": 1},
            "venue_row": {"id": 2},
        },
        exit_leg={
            "payload": {"side": "SELL"},
            "ack_raw": {"orderId": 3},
            "venue_row": {"id": 4},
        },
        entry_fill={"fill_id": "2", "symbol": "SOLUSDT"},
        exit_fill={"fill_id": "4", "symbol": "SOLUSDT"},
        funding={"status": "NONE_OBSERVED"},
        flat={"flat": True},
        capture={"observations": 10},
        sample={"state": "COMPLETE"},
        sequence={"payload": {"events": 2}},
        research_run_id="run-1",
        projection_probe={"projection": "VERIFIED", "rows_checked": 1},
        status="COMPLETE_SAMPLE",
        recorded_at_utc="2026-09-26T00:00:00Z",
        bbo_legs=(_entry_bbo_leg(),),
    )


def test_record_carries_every_required_attempt_fact():
    record = _record()
    assert record["version"] == EVIDENCE_VERSION
    assert record["declaration"]["fingerprint"] == _Scope.declaration_fingerprint
    assert record["identity"]["research_unit_ref"] == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert record["identity"]["lock_sha256"] == _Scope.lock_sha256
    assert record["identity"]["dataset_identity_fingerprint"] == (
        _Scope.dataset_identity_fingerprint
    )
    assert record["identity"]["hypothesis_mapping_fingerprint"] == _Scope.mapping_fingerprint
    assert record["authorization"]["authorization_id"] == "HG-1-SOLUSDT-1"
    assert record["scope"]["symbol"] == "SOLUSDT"
    assert record["scope"]["direction"] == "LONG"
    assert record["scope"]["account_scope"] == "FUT-ACCT-SCOPE-1"
    assert record["entry"]["venue_row"] == {"id": 2}
    assert record["exit"]["venue_row"] == {"id": 4}
    assert record["economic_sample"] == {"state": "COMPLETE"}
    assert record["research_run_id"] == "run-1"
    assert record["status"] == "COMPLETE_SAMPLE"
    assert record["bbo"]["required_legs"] == ["ENTRY", "EXIT"]
    assert record["safety"]["real_trading_eligible"] is False
    assert json.loads(json.dumps(record))["scope"]["maximum_notional"] == "50"


def test_bbo_leg_evidence_reports_venue_time_and_receive_clock_age():
    leg = _entry_bbo_leg()
    assert leg["authority_clock"] == "local_receive_time"
    assert leg["observation_missing"] is False
    assert leg["source"].startswith("REAL_VENUE_MARKET_STREAM")
    assert leg["venue_event_time"] == "2026-09-25T15:11:31.947000Z"
    assert leg["local_receive_time"] == "2026-09-25T15:11:46.600160Z"
    # quote age at the moment the fill row was received (fill_receive - observation_receive)
    assert leg["arrival_age_ms"] == pytest.approx(299.84, abs=1.0)
    assert leg["bid"] == "120.5500"


def test_missing_observation_is_reported_as_missing_never_faked():
    leg = bbo_leg_evidence(
        _Store(),
        leg_role="EXIT",
        fill=_Fill(fill_id="4", symbol="SOLUSDT", arrival_bbo_observation_id=""),
    )
    assert leg["observation_missing"] is True
    assert leg["arrival_bbo_observation_id"] == ""
    assert leg["local_receive_time"] == ""
    assert leg["arrival_age_ms"] is None


def test_evidence_is_append_only(tmp_path):
    first = persist_evidence("BM-EDGE-FUTURES-ROUNDTRIP-1", _record(), root=tmp_path)
    persist_evidence(
        "BM-EDGE-FUTURES-ROUNDTRIP-1", {**_record(), "attempt_id": "HG1-E-2"}, root=tmp_path
    )
    lines = first.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["attempt_id"] == "HG1-E-1790349105000"
    assert json.loads(lines[1])["attempt_id"] == "HG1-E-2"
    assert first.name == "evidence.jsonl"
    assert first.parent.name == "BM-EDGE-FUTURES-ROUNDTRIP-1"


def test_persistence_failure_is_a_hard_failure(tmp_path):
    blocking = tmp_path / "not-a-dir"
    blocking.write_text("x", encoding="utf-8")
    with pytest.raises(FuturesMeasurementEvidenceError, match="EVIDENCE_PERSISTENCE_FAILURE"):
        persist_evidence("unit", _record(), root=blocking)
    with pytest.raises(FuturesMeasurementEvidenceError, match="UNIT_REF_MISSING"):
        persist_evidence("", _record(), root=tmp_path)


def test_append_jsonl_record_creates_parent_dirs(tmp_path):
    target = append_jsonl_record(tmp_path / "a" / "b" / "x.jsonl", {"k": "v"})
    assert target.read_text(encoding="utf-8").strip() == '{"k": "v"}'
