"""D-RC-02 Option A compatibility tests (acceptance-first, fail-closed).

Scope (Human Decision D-RC-02 = [A] Minimal compatibility fix):

    A1  admission_path str / Path must have identical semantics
    A2  economic measurement contract identity as the canonical cost entry

No lock/admission artifact is modified: tampered inputs are copies written under
``tmp_path``.  RG-05 / RCS-11 historical behaviour must stay unchanged.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.research_unit_resolver import (
    ResearchUnitResolutionError,
    resolve_research_unit,
)
from sigforge.contracts.bootstrap_measurement_dataset import (
    economic_measurement_contract_identity,
    economic_measurement_contract_payload,
)

REPO = Path(__file__).resolve().parents[1]
FUTURES_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
FUTURES_LOCK = FUTURES_DIR / "lock.json"
FUTURES_ADMISSION = FUTURES_DIR / "admission.json"
RG05_LOCK = REPO / "docs/research/rg-05/research_unit_lock.json"
RCS11_LOCK = REPO / "docs/research/rcs-11/research_unit_lock.json"

ECONOMIC_IDENTITY = "9c596df4d705b89911571496cb097692c159de7df877b2889515febab4d62cb4"
ECONOMIC_COST_REF = f"economic-measurement-contract:{ECONOMIC_IDENTITY}"


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reseal(document: dict, key: str) -> dict:
    """Recompute a self-excluding fingerprint field after an intentional tamper."""
    return {**document, key: _fingerprint({k: v for k, v in document.items() if k != key})}


def _write_lock(tmp_path: Path, **overrides) -> Path:
    lock = {
        "lock_type": "ru-lock-v1",
        "research_unit_id": "RU-A1",
        "identity_state": "FROZEN",
        "classification_state": "FINAL",
        "lock_state": "LOCKED",
        "locked_at_utc": "2026-09-22T00:00:00Z",
        "hypothesis_family_id": "HYP-1",
        "factor_family_ids": ["FACTOR-1"],
        "strategy_logic_fingerprint": "1" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
        "universe": {"market": "usdt-m-futures", "venue": "binance"},
        "dataset_refs": [{"path": "data/a.csv", "evidence_role": "ALPHA_EVIDENCE"}],
        "dataset_fingerprint": "2" * 64,
        "evaluation_contract": {"version": "eval-v1"},
        "economic_unit_version": "economic-v1",
        "cost_model_ref": "cost-v1",
        "admission_sha256": "4" * 64,
    }
    lock.update(overrides)
    lock["identity_sha256"] = _fingerprint(
        {
            key: lock.get(key)
            for key in (
                "hypothesis_family_id",
                "factor_family_ids",
                "strategy_logic_fingerprint",
                "research_timeframe",
                "strategy_timeframe",
            )
        }
    )
    lock = _reseal(lock, "lock_sha256")
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _write_admission(tmp_path: Path, *, unit_id: str = "RU-A1") -> Path:
    admission = {
        "research_unit_id": unit_id,
        "identity_state": "BOUNDARY_ONLY",
        "classification_state": "PENDING_IDENTITY",
        "admission_sha256": "0" * 64,
    }
    admission = _reseal(admission, "admission_sha256")
    path = tmp_path / "admission.json"
    path.write_text(json.dumps(admission, sort_keys=True, indent=2), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- A1


def test_a1_str_and_path_admission_are_equivalent(tmp_path: Path):
    lock = _write_lock(tmp_path, admission_sha256="pending")
    admission = _write_admission(tmp_path)
    admission_sha = json.loads(admission.read_text(encoding="utf-8"))["admission_sha256"]
    lock_payload = json.loads(lock.read_text(encoding="utf-8"))
    lock_payload["admission_sha256"] = admission_sha
    lock.write_text(
        json.dumps(_reseal(lock_payload, "lock_sha256"), sort_keys=True, indent=2),
        encoding="utf-8",
    )

    from_str = resolve_research_unit(lock, admission_path=str(admission))
    from_path = resolve_research_unit(lock, admission_path=admission)
    assert from_str.model_dump() == from_path.model_dump()
    assert from_str.research_unit_ref == "RU-A1"


def test_a1_missing_admission_stays_fail_closed(tmp_path: Path):
    lock = _write_lock(tmp_path)
    missing = tmp_path / "nope.json"
    with pytest.raises(ResearchUnitResolutionError, match="ADMISSION_ARTIFACT_MALFORMED"):
        resolve_research_unit(lock, admission_path=str(missing))
    with pytest.raises(ResearchUnitResolutionError, match="ADMISSION_ARTIFACT_MALFORMED"):
        resolve_research_unit(lock, admission_path=missing)


# --------------------------------------------------------------------------- A2


def test_a2_economic_contract_payload_keeps_canonical_cost_semantics():
    payload = economic_measurement_contract_payload()
    assert payload["cost_components"] == ["fee", "slippage", "funding"]
    assert payload["net_bps_formula"] == (
        "(gross_pnl - fee - slippage - funding) / entry_notional * 10000"
    )
    assert payload["cost_missing_rule"] == "UNKNOWN (never zero-filled)"
    assert economic_measurement_contract_identity() == ECONOMIC_IDENTITY


def test_a2_real_futures_unit_resolves_through_the_economic_contract():
    unit = resolve_research_unit(FUTURES_LOCK, admission_path=FUTURES_ADMISSION)
    declared = json.loads(FUTURES_LOCK.read_text(encoding="utf-8"))["evaluation_contract"][
        "economic_measurement_contract_identity"
    ]
    assert declared == ECONOMIC_IDENTITY
    assert unit.research_unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert unit.cost_model_ref == ECONOMIC_COST_REF
    assert unit.economic_unit_version == "hg09-economic-unit-v1"
    assert unit.lifecycle_state == "LOCKED"


def test_a2_identity_mismatch_fail_closed(tmp_path: Path):
    lock = json.loads(FUTURES_LOCK.read_text(encoding="utf-8"))
    contract = dict(lock["evaluation_contract"])
    contract["economic_measurement_contract_identity"] = "f" * 64
    tampered = _reseal({**lock, "evaluation_contract": contract}, "lock_sha256")
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(tampered, indent=2), encoding="utf-8")

    with pytest.raises(
        ResearchUnitResolutionError,
        match="ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MISMATCH",
    ):
        resolve_research_unit(path, admission_path=FUTURES_ADMISSION)


def test_a2_missing_cost_semantics_fail_closed(tmp_path: Path):
    lock = _reseal(
        {
            k: v
            for k, v in json.loads(FUTURES_LOCK.read_text(encoding="utf-8")).items()
            if k not in {"lock_sha256", "cost_model_ref"}
        }
        | {
            "evaluation_contract": {
                "version": "eval-v1",
                "economic_unit_version": "hg09-economic-unit-v1",
            }
        },
        "lock_sha256",
    )
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock, indent=2), encoding="utf-8")
    with pytest.raises(ResearchUnitResolutionError, match="COST_MODEL_REF_MISSING"):
        resolve_research_unit(path, admission_path=FUTURES_ADMISSION)


# ------------------------------------------------------------------- regression


def test_legacy_cost_branch_unchanged(tmp_path: Path):
    cost = {"cost_rt_bps": 14, "cost_composition": "fee 5 bps/side + slippage 2 bps/side"}
    lock = _write_lock(
        tmp_path,
        cost_model_ref="",
        evaluation_contract={"version": "eval-v1", **cost},
    )
    unit = resolve_research_unit(lock)
    assert unit.cost_model_ref == "cost-" + _fingerprint(cost)


def test_historical_locks_keep_fail_closed():
    for lock in (RG05_LOCK, RCS11_LOCK):
        with pytest.raises(ResearchUnitResolutionError, match="RESEARCH_UNIT_NOT_ADMITTED"):
            resolve_research_unit(lock)
