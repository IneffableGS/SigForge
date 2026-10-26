"""Research-unit layer ResearchUnit identity binding tests (generic unit fixtures only)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.research_unit_binding import (
    bind_research_unit,
    is_legacy_unit_reference,
)
from sigforge.application.research_unit_resolver import ResearchUnitResolutionError


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _write_admission(path: Path, *, unit: str) -> dict:
    admission = {
        "schema_version": "ru-admission-v1",
        "research_unit_id": unit,
        "parent_unit_id": None,
        "predecessor_ids": [],
        "identity_state": "BOUNDARY_ONLY",
        "classification_state": "PENDING_IDENTITY",
        "data_universe": {"market": "usdt-m-futures", "venue": "binance"},
        "claim_boundary": "test",
        "failure_condition": "test",
        "budget": {"tests_conducted_max": 1},
        "oos_contract_ref": {"name": "claim_plane", "version": "v1", "hash": "a" * 64},
        "prereg_spec_path": "docs/research/UNIT/preregistration.md",
        "baseline_git_head": "b" * 40,
        "created_at_utc": "2026-09-22T00:00:00Z",
        "admitted_at_utc": "2026-09-22T00:00:00Z",
        "human_decision": "APPROVED",
        "approver": "test-gate",
        "recorded_at_utc": "2026-09-22T00:00:01Z",
        "lock_state": "NOT_LOCKED",
        "spec_sha256": "c" * 64,
    }
    admission["admission_sha256"] = _fingerprint(
        {k: v for k, v in admission.items() if k != "admission_sha256"}
    )
    path.write_text(json.dumps(admission, sort_keys=True, indent=2), encoding="utf-8")
    return admission


def _write_lock(path: Path, *, unit: str, admission_sha: str) -> dict:
    identity_payload = {
        "hypothesis_family_id": "FAM-9",
        "factor_family_ids": ["FAC-9"],
        "strategy_logic_fingerprint": "d" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
    }
    lock = {
        "lock_type": "ru-lock-v1",
        "research_unit_id": unit,
        "identity_state": "FROZEN",
        "classification_state": "FINAL",
        "lock_state": "LOCKED",
        "locked_at_utc": "2026-09-23T00:00:00Z",
        "hypothesis_family_id": "FAM-9",
        "factor_family_ids": ["FAC-9"],
        "strategy_logic_fingerprint": "d" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
        "universe": {"market": "usdt-m-futures", "venue": "binance"},
        "dataset_refs": [{"path": "data/a.csv", "evidence_role": "ALPHA_EVIDENCE"}],
        "dataset_fingerprint": "e" * 64,
        "evaluation_contract": {"version": "eval-v1"},
        "economic_unit_version": "economic-v1",
        "cost_model_ref": "cost-v1",
        "classification": "R2",
        "identity_sha256": _fingerprint(identity_payload),
        "spec_sha256": "f" * 64,
        "admission_sha256": admission_sha,
        "baseline_git_head": "b" * 40,
        "identity_payload_basis": {"base_fields": list(identity_payload)},
    }
    lock["lock_sha256"] = _fingerprint(
        {k: v for k, v in lock.items() if k != "lock_sha256"}
    )
    path.write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="utf-8")
    return lock


def _valid_triple(tmp_path: Path, *, unit: str = "RU-BIND-1"):
    admission_path = tmp_path / "admission.json"
    lock_path = tmp_path / "lock.json"
    admission = _write_admission(admission_path, unit=unit)
    lock = _write_lock(lock_path, unit=unit, admission_sha=admission["admission_sha256"])
    return admission_path, lock_path, admission, lock


def test_valid_unit_binds_verified_identity(tmp_path: Path) -> None:
    admission_path, lock_path, admission, lock = _valid_triple(tmp_path)
    binding = bind_research_unit(
        research_unit_ref="RU-BIND-1",
        admission_path=admission_path,
        lock_path=lock_path,
    )
    assert binding.research_unit_ref == "RU-BIND-1"
    assert binding.admission_sha256 == admission["admission_sha256"]
    assert binding.lock_sha256 == lock["lock_sha256"]
    assert binding.classification == "R2"
    assert binding.evidence


def test_missing_admission_fails_closed(tmp_path: Path) -> None:
    _, lock_path, _, _ = _valid_triple(tmp_path)
    with pytest.raises(ResearchUnitResolutionError):
        bind_research_unit(
            research_unit_ref="RU-BIND-1",
            admission_path=tmp_path / "no-such-admission.json",
            lock_path=lock_path,
        )


def test_tampered_lock_fails_closed(tmp_path: Path) -> None:
    admission_path, lock_path, _, _ = _valid_triple(tmp_path)
    payload = json.loads(lock_path.read_text(encoding="utf-8"))
    payload["classification"] = "R1"
    lock_path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(ResearchUnitResolutionError):
        bind_research_unit(
            research_unit_ref="RU-BIND-1",
            admission_path=admission_path,
            lock_path=lock_path,
        )


def test_admission_lock_mismatch_fails_closed(tmp_path: Path) -> None:
    admission_path, _, _, _ = _valid_triple(tmp_path)
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    _, other_lock, _, _ = _valid_triple(other_dir, unit="RU-BIND-2")
    del other_lock
    with pytest.raises(ResearchUnitResolutionError):
        bind_research_unit(
            research_unit_ref="RU-BIND-1",
            admission_path=admission_path,
            lock_path=other_dir / "lock.json",
        )


def test_caller_fake_lock_sha_fails_closed(tmp_path: Path) -> None:
    admission_path, lock_path, _, lock = _valid_triple(tmp_path)
    with pytest.raises(ResearchUnitResolutionError):
        bind_research_unit(
            research_unit_ref="RU-BIND-1",
            admission_path=admission_path,
            lock_path=lock_path,
            caller_lock_sha256="0" * 64 if lock["lock_sha256"] != "0" * 64 else "1" * 64,
        )


def test_missing_triple_is_explicitly_legacy() -> None:
    assert is_legacy_unit_reference(
        research_unit_ref="", admission_path=None, lock_path=None
    )
    assert is_legacy_unit_reference(
        research_unit_ref="RU-BIND-1", admission_path=None, lock_path=None
    )
    assert not is_legacy_unit_reference(
        research_unit_ref="RU-BIND-1",
        admission_path="admission.json",
        lock_path="lock.json",
    )
