from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.research_unit_resolver import (
    ResearchUnitResolutionError,
    resolve_research_unit,
)


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _write_lock(tmp_path: Path, *, lock_state: str = "LOCKED") -> Path:
    identity_payload = {
        "hypothesis_family_id": "HYP-1",
        "factor_family_ids": ["FACTOR-1"],
        "strategy_logic_fingerprint": "1" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
    }
    lock = {
        "lock_type": "ru-lock-v1",
        "research_unit_id": "RU-1",
        "identity_state": "FROZEN",
        "classification_state": "FINAL",
        "lock_state": lock_state,
        "locked_at_utc": "2026-09-22T00:00:00Z",
        "hypothesis_family_id": "HYP-1",
        "factor_family_ids": ["FACTOR-1"],
        "strategy_logic_fingerprint": "1" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
        "universe": {"market": "usdt-m-futures", "venue": "binance"},
        "dataset_refs": [
            {"path": "data/a.csv", "evidence_role": "ALPHA_EVIDENCE"}
        ],
        "dataset_fingerprint": "2" * 64,
        "evaluation_contract": {"version": "eval-v1"},
        "economic_unit_version": "economic-v1",
        "cost_model_ref": "cost-v1",
        "classification": "R2",
        "identity_sha256": _fingerprint(identity_payload),
        "spec_sha256": "3" * 64,
        "admission_sha256": "4" * 64,
        "baseline_git_head": "5" * 40,
        "identity_payload_basis": {"base_fields": list(identity_payload)},
    }
    lock["lock_sha256"] = _fingerprint(
        {key: value for key, value in lock.items() if key != "lock_sha256"}
    )
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _mutate_json(path: Path, key: str, value: object) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload[key] = value
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")


def test_locked_research_unit_identity_excludes_metadata(tmp_path: Path) -> None:
    lock = _write_lock(tmp_path)
    first = resolve_research_unit(lock)
    payload = json.loads(lock.read_text(encoding="utf-8"))
    payload["locked_at_utc"] = "2026-09-23T00:00:00Z"
    payload["producer_identity"] = "another-producer"
    payload["lock_sha256"] = _fingerprint(
        {key: value for key, value in payload.items() if key != "lock_sha256"}
    )
    lock.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    second = resolve_research_unit(lock)
    assert first.research_unit_identity_sha256 == second.research_unit_identity_sha256


def test_unlocked_unit_is_blocked(tmp_path: Path) -> None:
    lock = _write_lock(tmp_path, lock_state="NOT_LOCKED")
    with pytest.raises(ResearchUnitResolutionError, match="RESEARCH_UNIT_NOT_ADMITTED"):
        resolve_research_unit(lock)


def test_lock_hash_mismatch_is_blocked(tmp_path: Path) -> None:
    lock = _write_lock(tmp_path)
    _mutate_json(lock, "lock_sha256", "0" * 64)
    with pytest.raises(ResearchUnitResolutionError, match="LOCK_FINGERPRINT_MISMATCH"):
        resolve_research_unit(lock)


def test_missing_dataset_declaration_is_blocked(tmp_path: Path) -> None:
    lock = _write_lock(tmp_path)
    payload = json.loads(lock.read_text(encoding="utf-8"))
    payload["dataset_refs"] = []
    payload["lock_sha256"] = _fingerprint(
        {key: value for key, value in payload.items() if key != "lock_sha256"}
    )
    lock.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(ResearchUnitResolutionError, match="DATASET_DECLARATION_MISSING"):
        resolve_research_unit(lock)


def test_dataset_files_are_verified_when_root_is_supplied(tmp_path: Path) -> None:
    lock = _write_lock(tmp_path)
    with pytest.raises(ResearchUnitResolutionError, match="DATASET_FILE_MISSING"):
        resolve_research_unit(lock, dataset_root=tmp_path)
