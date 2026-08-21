"""P0: pilot evidence namespace isolation + append-only + secret rejection."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.pilot.evidence import (
    PilotEvidenceError,
    PilotEvidenceStore,
)


def _base_record() -> dict:
    return {
        "pilot_run_id": "run-1",
        "phase": "p3_mainnet_50",
        "timestamp": "2026-08-22T00:00:00Z",
        "symbol": "SOL/USDT",
        "side": "long",
        "requested_notional": "10.00",
        "actual_notional": "10.00",
        "intent_source": "HUMAN",
        "execution_truth": {"order_id": "o-1"},
        "fill_truth": {"fill_price": "150.0", "amount": "0.0666"},
        "reconciliation_result": {"passed": True},
        "tca": {"cost_complete": False},
        "watchdog_state": "not_running",
        "safety_state": "normal",
        "approval_state": "confirmed",
        "stop_reason": None,
        "candidate_id": None,
        "evidence_id": None,
        "dataset_fingerprint": None,
        "snapshot_manifest_id": None,
        "certification_status": None,
    }


def test_append_and_read(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    stored = store.append("run-1", _base_record())
    assert stored["record_id"]
    records = store.records("run-1")
    assert len(records) == 1
    assert records[0]["symbol"] == "SOL/USDT"


def test_append_only_never_rewrites(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    store.append("run-1", _base_record())
    store.append("run-1", _base_record())
    assert len(store.records("run-1")) == 2
    # line count must equal record count (append, never truncate)
    lines = (tmp_path / "pilot" / "evidence" / "run-1.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert len(lines) == 2


def test_namespace_is_pilot_only(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    with pytest.raises(PilotEvidenceError):
        store.append(
            "run-1",
            {**_base_record(), "namespace": "certification"},
        )


def test_certification_fields_must_be_explicit_none(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    rec = _base_record()
    del rec["certification_status"]
    with pytest.raises(PilotEvidenceError):
        store.append("run-1", rec)
    rec = _base_record()
    rec["certification_status"] = "certified"
    with pytest.raises(PilotEvidenceError):
        store.append("run-1", rec)


def test_secret_values_rejected(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    for key in ("api_key", "api_secret", "authorization", "credential", "token"):
        rec = _base_record()
        rec[key] = "super-secret"
        with pytest.raises(PilotEvidenceError):
            store.append("run-1", rec)


def test_real_trading_eligible_mutation_rejected(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    with pytest.raises(PilotEvidenceError):
        store.append(
            "run-1",
            {**_base_record(), "real_trading_eligible": True},
        )


def test_promotion_write_keys_rejected(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    with pytest.raises(PilotEvidenceError):
        store.append(
            "run-1",
            {**_base_record(), "promotion_stage": "R7"},
        )


def test_evidence_physically_isolated_from_certification_paths(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    store.append("run-1", _base_record())
    rel = [
        p.relative_to(tmp_path).as_posix()
        for p in tmp_path.rglob("*")
        if p.is_file()
    ]
    assert all("promotion" not in r for r in rel)
    assert all(not r.startswith("data/alpha") for r in rel)

