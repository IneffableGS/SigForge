"""HG-BM-07A: canonical measurement dataset contract + mapping + run binding."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.contracts.bootstrap_measurement_dataset import (
    DEFAULT_UNIVERSE_BINDING_SEMANTICS,
    EVIDENCE_TYPE,
    REASON_FORBIDDEN_KEY,
    REASON_SCOPE_NON_CANONICAL,
    BootstrapMeasurementDatasetError,
    canonical_scope,
    dataset_declaration_bytes,
    dataset_declaration_contract_fingerprint,
    dataset_declaration_fingerprint,
    dataset_declaration_payload,
    economic_measurement_contract_identity,
    exclusion_contract_identity,
    inclusion_contract_identity,
    procedure_identity,
    scope_identity,
    verify_dataset_declaration,
)
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
    validate_hypothesis_mapping,
)
from sigforge.contracts.research_run import compute_research_run_id, run_identity_payload

_UNIT = "BM-EDGE-ROUNDTRIP-1"
_LOCK = "3718e08f9bcfb5e737ed9708740c4d8f9cf0e20c264e5ce4f41e57c946356ee2"
_IDENTITY = "8381501d92175fe625161b8a0b9caab271a697659a856a6ab07adfa177e64e3f"
_MAPPING = "ae162f2661df685aa278cba84a1dc74052f5ad251c9753aa80f2e2c14417034b"


def _scope(**overrides):
    base = dict(
        window_start="2026-09-20T00:00:00Z",
        window_end="2026-09-21T00:00:00Z",
        symbol_allowlist=["BTC/USDT"],
        maximum_notional=Decimal("25"),
        maximum_capital=Decimal("50"),
    )
    base.update(overrides)
    return canonical_scope(**base)


def _declaration(**overrides):
    base = dict(
        research_unit_ref=_UNIT,
        research_unit_lock_sha256=_LOCK,
        research_unit_identity_sha256=_IDENTITY,
        hypothesis_mapping_fingerprint=_MAPPING,
        procedure_identity=procedure_identity(),
        inclusion_contract_identity=inclusion_contract_identity(),
        exclusion_contract_identity=exclusion_contract_identity(),
        economic_measurement_contract_identity=economic_measurement_contract_identity(),
        scope=_scope(),
        universe_binding_semantics=DEFAULT_UNIVERSE_BINDING_SEMANTICS,
        dataset_provenance={"declaration_source": "T4_FINAL_MEASUREMENT_DATASET_DECLARATION"},
    )
    base.update(overrides)
    return dataset_declaration_payload(**base)


# -- identity determinism ------------------------------------------------------


def test_contract_identities_are_deterministic() -> None:
    assert procedure_identity() == procedure_identity()
    assert inclusion_contract_identity() == inclusion_contract_identity()
    assert exclusion_contract_identity() == exclusion_contract_identity()
    assert economic_measurement_contract_identity() == (
        economic_measurement_contract_identity()
    )
    assert dataset_declaration_contract_fingerprint() == (
        dataset_declaration_contract_fingerprint()
    )


def test_declaration_fingerprint_is_deterministic() -> None:
    first = dataset_declaration_fingerprint(_declaration())
    second = dataset_declaration_fingerprint(_declaration())
    assert first == second
    assert _declaration()["evidence_type"] == EVIDENCE_TYPE


def test_canonical_scope_is_order_and_duplicate_insensitive() -> None:
    a = _scope(symbol_allowlist=["BTC/USDT", "SOL/USDT"])
    b = _scope(symbol_allowlist=["SOL/USDT", "BTC/USDT", "BTC/USDT"])
    assert a == b
    assert a["symbol_allowlist"] == ["BTC/USDT", "SOL/USDT"]
    assert scope_identity(a) == scope_identity(b)


def test_canonical_scope_timestamp_representation_is_stable() -> None:
    a = _scope(window_start="2026-09-20T00:00:00Z")
    b = _scope(window_start="2026-09-20T08:00:00+08:00")
    assert a["window_start"] == b["window_start"]
    assert scope_identity(a) == scope_identity(b)


def test_scope_negative_cases() -> None:
    with pytest.raises(BootstrapMeasurementDatasetError):
        _scope(window_start="2026-09-22T00:00:00Z", window_end="2026-09-21T00:00:00Z")
    with pytest.raises(BootstrapMeasurementDatasetError):
        _scope(symbol_allowlist=[])
    with pytest.raises(BootstrapMeasurementDatasetError):
        _scope(maximum_notional=Decimal("0"))


# -- dataset identity sensitivity ---------------------------------------------


def _dataset_identity(tmp_path: Path, payload: dict):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "declaration.json"
    path.write_bytes(dataset_declaration_bytes(payload))
    identity = build_dataset_identity(
        dataset_ref="BM-EDGE-ROUNDTRIP-1-DATASET",
        files=["declaration.json"],
        lock_sha256=_LOCK,
        root=tmp_path,
        rows=0,
    )
    return identity, path


def test_same_declaration_same_dataset_identity(tmp_path: Path) -> None:
    first, _ = _dataset_identity(tmp_path, _declaration())
    second, _ = _dataset_identity(tmp_path, _declaration())
    assert first.dataset_sha256 == second.dataset_sha256
    assert first.dataset_identity_fingerprint == second.dataset_identity_fingerprint
    ok, reasons = verify_dataset_identity(first, root=tmp_path)
    assert ok is True, reasons


@pytest.mark.parametrize(
    "override",
    [
        {"scope": _scope(maximum_notional=Decimal("30"))},
        {"scope": _scope(symbol_allowlist=["BTC/USDT", "ETH/USDT"])},
        {"scope": _scope(window_end="2026-09-22T00:00:00Z")},
        {"hypothesis_mapping_fingerprint": "c" * 64},
        {"procedure_identity": "d" * 64},
        {"inclusion_contract_identity": "e" * 64},
        {"exclusion_contract_identity": "f" * 64},
        {"research_unit_identity_sha256": "a" * 64},
    ],
)
def test_dataset_identity_changes_when_contract_or_scope_changes(
    tmp_path: Path, override: dict
) -> None:
    base, _ = _dataset_identity(tmp_path / "base", _declaration())
    changed, _ = _dataset_identity(tmp_path / "changed", _declaration(**override))
    assert base.dataset_identity_fingerprint != changed.dataset_identity_fingerprint


def test_declaration_bytes_are_canonical_and_forbidden_fields_rejected() -> None:
    payload = _declaration()
    raw = dataset_declaration_bytes(payload).decode("utf-8")
    assert raw.endswith("\n")
    assert json.loads(raw) == payload
    with pytest.raises(BootstrapMeasurementDatasetError) as exc:
        dataset_declaration_bytes({**payload, "realized_pnl": "1"})
    assert REASON_FORBIDDEN_KEY in str(exc.value)


def test_declaration_verification_is_fail_closed() -> None:
    payload = _declaration()
    ok, reasons = verify_dataset_declaration(payload)
    assert ok is True, reasons
    broken = dict(payload)
    broken.pop("inclusion_contract_identity")
    ok, reasons = verify_dataset_declaration(broken)
    assert ok is False and any("inclusion" in r for r in reasons)

    noncanonical = dict(payload)
    noncanonical["canonical_scope"] = {
        **payload["canonical_scope"],
        "symbol_allowlist": ["SOL/USDT", "BTC/USDT"],
    }
    ok, reasons = verify_dataset_declaration(noncanonical)
    assert ok is False and REASON_SCOPE_NON_CANONICAL in reasons

    wrong_procedure = dict(payload)
    wrong_procedure["procedure_identity"] = "b" * 64
    ok, reasons = verify_dataset_declaration(wrong_procedure)
    assert ok is False and "PROCEDURE_IDENTITY_MISMATCH" in reasons


def test_post_hoc_result_data_cannot_change_frozen_dataset_identity(
    tmp_path: Path,
) -> None:
    identity, path = _dataset_identity(tmp_path, _declaration())
    before = identity.dataset_identity_fingerprint
    # execution results live outside the declaration / dataset bytes
    execution_results = {"fills": ["f1", "f2"], "net_bps": "12.5"}
    assert execution_results["net_bps"] == "12.5"
    after = build_dataset_identity(
        dataset_ref="BM-EDGE-ROUNDTRIP-1-DATASET",
        files=["declaration.json"],
        lock_sha256=_LOCK,
        root=tmp_path,
        rows=0,
    ).dataset_identity_fingerprint
    assert before == after
    assert path.exists()


# -- hypothesis mapping --------------------------------------------------------


def test_active_mapping_validates_and_negatives_fail() -> None:
    tmp = Path("docs/registries")
    store = HypothesisMappingStore.from_root(tmp)
    identity = HypothesisIdentity(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
    )
    ok, reasons = store.validate(identity)
    assert ok is True, reasons
    assert identity.mapping_fingerprint == _MAPPING

    missing = HypothesisIdentity(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-UNKNOWN",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
    )
    ok, reasons = store.validate(missing)
    assert ok is False and "HYPOTHESIS_MAPPING_MISSING" in reasons

    mismatch = HypothesisIdentity(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V2",
    )
    ok, reasons = store.validate(mismatch)
    assert ok is False and "HYPOTHESIS_MAPPING_MISMATCH" in reasons


def test_inactive_and_tampered_mapping_records_fail() -> None:
    record = HypothesisMappingRecord(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
        effective_version="bm-edge-roundtrip-v1",
        status="REVOKED",
    )
    identity = HypothesisIdentity(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
    )
    ok, reasons = validate_hypothesis_mapping(identity, [record])
    assert ok is False and "HYPOTHESIS_MAPPING_NOT_ACTIVE" in reasons

    tampered = HypothesisMappingRecord(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
        effective_version="other-version",
        status="ACTIVE",
    )
    assert tampered.mapping_fingerprint == identity.mapping_fingerprint
    assert tampered.record_fingerprint != HypothesisMappingRecord(
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        research_hypothesis_ref="BM-EDGE-RT-1",
        production_hypothesis_id="BM-EDGE-ROUNDTRIP-V1",
        effective_version="bm-edge-roundtrip-v1",
        status="ACTIVE",
    ).record_fingerprint


# -- ResearchRun binding -------------------------------------------------------


def test_research_run_identity_uses_research_declaration_kind(tmp_path: Path) -> None:
    identity, _ = _dataset_identity(tmp_path, _declaration())
    run_id = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
        execution_model_ref=None,
    )
    payload = run_identity_payload(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
        execution_model_ref=None,
    )
    assert payload["run_kind"] == "RESEARCH_DECLARATION"
    assert payload["execution_model_ref"] is None
    assert run_id == compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
        execution_model_ref=None,
    )
    # the run identity is not an input of the dataset identity (no cycle)
    assert run_id not in json.dumps(dataset_declaration_bytes(_declaration()).decode())
    with pytest.raises(ValueError):
        run_identity_payload(
            run_kind="REAL_FILL_MEASUREMENT",
            research_unit_ref=_UNIT,
            lock_sha256=_LOCK,
            dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=_MAPPING,
            economic_unit_version="hg09-economic-unit-v1",
        )


def test_wrong_dataset_or_hypothesis_identity_changes_run_id(tmp_path: Path) -> None:
    identity, _ = _dataset_identity(tmp_path, _declaration())
    base = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
    )
    other_dataset = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint="9" * 64,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
    )
    other_hypothesis = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=_UNIT,
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint="8" * 64,
        economic_unit_version="hg09-economic-unit-v1",
    )
    assert base != other_dataset and base != other_hypothesis


# -- isolation -----------------------------------------------------------------


def test_rg05_and_ic_plane_isolation() -> None:
    lock = json.loads(
        Path("docs/research/BM-EDGE-ROUNDTRIP-1/lock.json").read_text(encoding="utf-8")
    )
    rg05 = json.loads(
        Path("docs/research/rg-05/research_unit_lock.json").read_text(encoding="utf-8")
    )
    assert lock["research_unit_id"] != rg05["research_unit_id"]
    assert lock["lock_sha256"] != rg05["lock_sha256"]
    assert lock["identity_sha256"] != rg05["identity_sha256"]
    assert lock["hypothesis_family_id"] != rg05["hypothesis_family_id"]
    assert "RG-05" not in json.dumps(lock)
    payload = _declaration()
    text = json.dumps(payload)
    assert "H06" not in text and "H07" not in text
    assert "factor_panel_phase13" not in text
    assert "ret_4h" not in text and "ret_24h" not in text


def test_declaration_rejects_missing_binding_fields() -> None:
    with pytest.raises(BootstrapMeasurementDatasetError):
        dataset_declaration_payload(
            research_unit_ref=_UNIT,
            research_unit_lock_sha256="",
            research_unit_identity_sha256=_IDENTITY,
            hypothesis_mapping_fingerprint=_MAPPING,
            procedure_identity=procedure_identity(),
            inclusion_contract_identity=inclusion_contract_identity(),
            exclusion_contract_identity=exclusion_contract_identity(),
            economic_measurement_contract_identity=economic_measurement_contract_identity(),
            scope=_scope(),
            universe_binding_semantics=DEFAULT_UNIVERSE_BINDING_SEMANTICS,
            dataset_provenance={"declaration_source": "x"},
        )
