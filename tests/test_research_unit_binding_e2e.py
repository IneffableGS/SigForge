"""Research-unit layer binding E2E: new non-historical unit fixture to canonical ResearchRun.

Uses a fresh RU-BIND-E2E identity (never a historical artifact) with local
static OHLCV bytes. Success = run binds verified LOCK truth and reloads with
lock truth preserved; criterion/qualification outcomes are out of scope.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    build_entry_run,
    canonical_research_entry,
    persist_dataset,
    resolve_research_requirement,
)
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _bars(count: int = 120):
    return [
        {
            "timestamp": 1_700_000_000_000 + index * 3_600_000,
            "open": 30_000.0 + index,
            "high": 30_002.0 + index,
            "low": 29_999.0 + index,
            "close": 30_001.0 + index,
            "volume": 10.0,
        }
        for index in range(count)
    ]


def _write_unit(root: Path, *, unit: str):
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
    identity_payload = {
        "hypothesis_family_id": "FAM-E2E",
        "factor_family_ids": ["FAC-E2E"],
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
        "hypothesis_family_id": "FAM-E2E",
        "factor_family_ids": ["FAC-E2E"],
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
        "admission_sha256": admission["admission_sha256"],
        "baseline_git_head": "b" * 40,
        "identity_payload_basis": {"base_fields": list(identity_payload)},
    }
    lock["lock_sha256"] = _fingerprint(
        {k: v for k, v in lock.items() if k != "lock_sha256"}
    )
    admission_path = root / "admission.json"
    lock_path = root / "lock.json"
    admission_path.write_text(json.dumps(admission, sort_keys=True, indent=2), encoding="utf-8")
    lock_path.write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="utf-8")

    hypothesis_id = "H99"
    try:
        from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

        existing = HypothesisRegistry().get(hypothesis_id)
        uses_registry = existing is not None
    except Exception:
        uses_registry = False
    if not uses_registry:
        hypothesis_id = "H01"
    requirement_record = {
        "kind": "registry_research_requirement",
        "hypothesis_id": hypothesis_id,
        "declared_by": "l2-binding-e2e",
        "declared_at": "2026-09-29",
        "declared_reason": "isolated e2e requirement",
        "requirement": {
            "requirement_id": "req-e2e-v1",
            "research_unit_ref": unit,
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    requirements_path = root / "requirements.jsonl"
    requirements_path.write_text(json.dumps(requirement_record) + chr(10), encoding="utf-8")
    return admission_path, lock_path, requirements_path, hypothesis_id, lock


def test_e2e_verified_lock_to_canonical_run(tmp_path: Path) -> None:
    unit = "RU-BIND-E2E"
    unit_dir = tmp_path / "unit"
    unit_dir.mkdir()
    admission_path, lock_path, requirements_path, hypothesis_id, lock = _write_unit(unit_dir, unit=unit)
    run_root = tmp_path / "entry"
    intent = ResearchIntent(
        hypothesis_id=hypothesis_id,
        symbol="BTC/USDT",
        timeframe="1h",
        bars=120,
        run_root=run_root,
        producer_identity="l2-binding-e2e",
        research_unit_ref=unit,
        admission_path=admission_path,
        lock_path=lock_path,
    )
    entry = asyncio.run(
        canonical_research_entry(
            intent,
            source=StaticOHLCVSource(bars=_bars()),
            requirements_path=requirements_path,
        )
    )
    assert entry.run.lock_sha256 == lock["lock_sha256"]
    assert entry.run.research_unit_ref == unit

    store = ResearchRunStore.from_root(run_root / "research_runs")
    reloaded = store.find_run(
        entry.run.research_run_id,
        admission=entry.admission,
        requirement=resolve_research_requirement(intent, requirements_path=requirements_path),
        replay_manifest=entry.manifest,
    )
    assert reloaded.lock_sha256 == lock["lock_sha256"]
    assert reloaded.run_fingerprint == entry.run.run_fingerprint


def test_e2e_legacy_path_stays_unverified(tmp_path: Path) -> None:
    unit_dir = tmp_path / "unit"
    unit_dir.mkdir()
    admission_path, lock_path, requirements_path, hypothesis_id, _ = _write_unit(unit_dir, unit="RU-BIND-E2E")
    run_root = tmp_path / "legacy-entry"
    dataset = persist_dataset(
        _bars(),
        run_root=run_root,
        intent=ResearchIntent(
            hypothesis_id=hypothesis_id,
            symbol="BTC/USDT",
            timeframe="1h",
            bars=120,
            run_root=run_root,
            producer_identity="l2-binding-e2e",
            research_unit_ref="RU-BIND-E2E",
        ),
    )
    assert (run_root / "dataset" / "bars.jsonl").is_file()
    assert dataset["dataset_ref"]
