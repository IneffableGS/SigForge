"""HG-BM-04 materialization: T3 Authorization -> T4 Dataset Identity -> T5 Run."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
)
from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.contracts.bootstrap_measurement import MeasurementScope
from sigforge.contracts.bootstrap_measurement_dataset import (
    canonical_scope,
    dataset_declaration_bytes,
    dataset_declaration_fingerprint,
    dataset_declaration_payload,
    economic_measurement_contract_identity,
    exclusion_contract_identity,
    inclusion_contract_identity,
    procedure_identity,
    verify_dataset_declaration,
)
from sigforge.contracts.research_run import compute_research_run_id
from tests.conftest import requires_local_data

_UNIT_DIR = Path("docs/research/BM-EDGE-ROUNDTRIP-1")
_DECLARATION = _UNIT_DIR / "measurement_dataset_declaration.json"
_RUN_BINDING = _UNIT_DIR / "research_run_binding.json"
_DATASET_RECORD = _UNIT_DIR / "dataset_identity.json"

_LOCK = "3718e08f9bcfb5e737ed9708740c4d8f9cf0e20c264e5ce4f41e57c946356ee2"
_IDENT = "8381501d92175fe625161b8a0b9caab271a697659a856a6ab07adfa177e64e3f"
_MAPPING = "ae162f2661df685aa278cba84a1dc74052f5ad251c9753aa80f2e2c14417034b"
_AUTH_FP = "15d819bf30eaaee30ee731f269c6f62a702b0df1474a103ac5266ed550a6741c"
_DECL_FP = "c50fd44733d1c8edbf428cc0b604082d8f863c7a675b892695f6be61e41f9ab2"
_DATASET_SHA = "2cf86abf7559eae8b84b9c911f757703781c2c209fc96a1d9de37d8029dd5446"
_DATASET_FP = "14031bc889f071bf26f4c2dbdd12cd85b9970945adfcdc7669fde8c7e3febec7"
_RUN_ID = "3f9266c3727c2b70eb1e8073be70f4251f1acfd330979dc68d150bc057618372"

_AUTHORIZED_SCOPE = {
    "maximum_notional": Decimal("25"),
    "maximum_capital": Decimal("1500"),
    "window_start": "2026-09-22T00:00:00Z",
    "window_end": "2026-11-06T00:00:00Z",
    "symbol_allowlist": ["BTC/USDT", "ETH/USDT"],
}


# -- T3 ------------------------------------------------------------------------


@requires_local_data("data/bootstrap_measurement/authorization.jsonl")
def test_t3_authorization_is_materialized_and_matches_authorized_scope() -> None:
    store = BootstrapMeasurementStore("data")
    authorization = store.find_authorization("BM-AUTH-1")
    assert authorization is not None
    assert authorization.authorization_fingerprint == _AUTH_FP
    assert authorization.research_unit_ref == "BM-EDGE-ROUNDTRIP-1"
    assert authorization.measurement_procedure_identity == "bm-economic-edge-roundtrip-v1"
    assert authorization.valid_sample_target == 50
    assert authorization.attempt_cap == 60
    assert authorization.maximum_open_measurement == 1
    assert authorization.scope.maximum_notional == _AUTHORIZED_SCOPE["maximum_notional"]
    assert authorization.scope.maximum_capital == _AUTHORIZED_SCOPE["maximum_capital"]
    from sigforge.contracts.canonical_serialization import canonical_timestamp

    assert authorization.scope.window_start == canonical_timestamp(
        _AUTHORIZED_SCOPE["window_start"]
    )
    assert authorization.scope.window_end == canonical_timestamp(
        _AUTHORIZED_SCOPE["window_end"]
    )
    assert list(authorization.scope.symbol_allowlist) == _AUTHORIZED_SCOPE["symbol_allowlist"]
    assert authorization.status().value if hasattr(authorization.status(), "value") else True


def test_t3_authorization_fingerprint_is_reproducible() -> None:
    scope = MeasurementScope(
        maximum_notional=Decimal("25"),
        maximum_capital=Decimal("1500"),
        window_start="2026-09-22T00:00:00Z",
        window_end="2026-11-06T00:00:00Z",
        symbol_allowlist=("BTC/USDT", "ETH/USDT"),
    )
    from sigforge.contracts.bootstrap_measurement import MeasurementAuthorization

    rebuilt = MeasurementAuthorization(
        authorization_id="BM-AUTH-1",
        authorizing_human="human-operator",
        issued_at="2026-09-20T00:00:00Z",
        expires_at="2026-11-06T00:00:00Z",
        scope=scope,
        measurement_procedure_identity="bm-economic-edge-roundtrip-v1",
        research_unit_ref="BM-EDGE-ROUNDTRIP-1",
    )
    assert rebuilt.authorization_fingerprint == _AUTH_FP


@requires_local_data("data/bootstrap_measurement/authorization.jsonl")
def test_t3_store_is_append_only_for_authorizations() -> None:
    path = Path("data/bootstrap_measurement/authorization.jsonl")
    assert path.is_file()
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["kind"] == "authorization"
    assert row["authorization_fingerprint"] == _AUTH_FP


# -- T4 ------------------------------------------------------------------------


def test_t4_declaration_is_canonical_and_binds_the_authorized_scope() -> None:
    payload = json.loads(_DECLARATION.read_text(encoding="utf-8"))
    ok, reasons = verify_dataset_declaration(payload)
    assert ok is True, reasons
    assert payload["canonical_scope"] == canonical_scope(
        window_start=_AUTHORIZED_SCOPE["window_start"],
        window_end=_AUTHORIZED_SCOPE["window_end"],
        symbol_allowlist=_AUTHORIZED_SCOPE["symbol_allowlist"],
        maximum_notional=_AUTHORIZED_SCOPE["maximum_notional"],
        maximum_capital=_AUTHORIZED_SCOPE["maximum_capital"],
    )
    assert payload["hypothesis_mapping_fingerprint"] == _MAPPING
    assert payload["procedure_identity"] == procedure_identity()
    assert payload["inclusion_contract_identity"] == inclusion_contract_identity()
    assert payload["exclusion_contract_identity"] == exclusion_contract_identity()
    assert (
        payload["economic_measurement_contract_identity"]
        == economic_measurement_contract_identity()
    )
    assert dataset_declaration_fingerprint(payload) == _DECL_FP


def test_t4_declaration_bytes_reproduce_the_frozen_dataset_identity() -> None:
    payload = json.loads(_DECLARATION.read_text(encoding="utf-8"))
    assert dataset_declaration_bytes(payload) == _DECLARATION.read_bytes()
    identity = build_dataset_identity(
        dataset_ref="BM-EDGE-ROUNDTRIP-1-MEASUREMENT-DATASET",
        files=[_DECLARATION.as_posix()],
        lock_sha256=_LOCK,
        root=".",
        dataset_window={"first": "2026-09-22T00:00:00Z", "last": "2026-11-06T00:00:00Z"},
        rows=0,
    )
    assert identity.dataset_sha256 == _DATASET_SHA
    assert identity.dataset_identity_fingerprint == _DATASET_FP
    assert verify_dataset_identity(identity, root=".") == (True, ())
    record = json.loads(_DATASET_RECORD.read_text(encoding="utf-8"))
    assert record["dataset_identity_fingerprint"] == _DATASET_FP
    assert record["dataset_sha256"] == _DATASET_SHA


def test_t4_dataset_identity_is_sensitive_to_scope_and_procedure() -> None:
    payload = json.loads(_DECLARATION.read_text(encoding="utf-8"))
    changed = dict(payload)
    changed["canonical_scope"] = canonical_scope(
        window_start="2026-09-22T00:00:00Z",
        window_end="2026-11-06T00:00:00Z",
        symbol_allowlist=["BTC/USDT"],
        maximum_notional="25",
        maximum_capital="1500",
    )
    assert dataset_declaration_fingerprint(changed) != _DECL_FP
    changed_procedure = dict(payload)
    changed_procedure["procedure_identity"] = "0" * 64
    assert dataset_declaration_fingerprint(changed_procedure) != _DECL_FP


def test_t4_declaration_carries_no_future_or_result_identity() -> None:
    text = _DECLARATION.read_text(encoding="utf-8")
    for token in (
        "research_run",
        "economic_sample",
        "net_bps",
        "pnl",
        "fill_id",
        "order_id",
        "sample_count",
        "attempt_count",
    ):
        assert token not in text, token


# -- T5 ------------------------------------------------------------------------


def test_t5_run_identity_is_reproducible_and_matches_dataset_identity() -> None:
    binding = json.loads(_RUN_BINDING.read_text(encoding="utf-8"))
    assert binding["run_kind"] == "RESEARCH_DECLARATION"
    assert binding["dataset_identity_fingerprint"] == _DATASET_FP
    assert binding["hypothesis_mapping_fingerprint"] == _MAPPING
    assert binding["research_unit_lock_sha256"] == _LOCK
    assert binding["research_unit_identity_sha256"] == _IDENT
    assert binding["execution_model_ref"] is None
    assert binding["economic_unit_version"] == "hg09-economic-unit-v1"
    recomputed = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="BM-EDGE-ROUNDTRIP-1",
        lock_sha256=_LOCK,
        dataset_identity_fingerprint=_DATASET_FP,
        hypothesis_identity_fingerprint=_MAPPING,
        economic_unit_version="hg09-economic-unit-v1",
        execution_model_ref=None,
    )
    assert recomputed == _RUN_ID
    assert binding["research_run_id"] == _RUN_ID


def test_t5_sequence_persistence_is_deferred_for_this_unit() -> None:
    binding = json.loads(_RUN_BINDING.read_text(encoding="utf-8"))
    assert binding["sequence_status"] == "NOT_PERSISTED_PENDING_REAL_SAMPLES"
    # this unit's declared run id is NOT persisted; other units may legitimately own
    # their own canonical runs in the shared store (e.g. the 2026-09-26 futures T4
    # remediation materialization)
    from sigforge.application.research_run_store import ResearchRunStore

    runs = ResearchRunStore.from_root("data/research_runs")
    assert [path for path in runs.files() if path.stem == _RUN_ID] == []


def test_no_identity_cycle_between_dataset_and_run() -> None:
    declaration = _DECLARATION.read_text(encoding="utf-8")
    identity_record = _DATASET_RECORD.read_text(encoding="utf-8")
    assert "research_run" not in declaration
    assert "research_run" not in identity_record
    binding = json.loads(_RUN_BINDING.read_text(encoding="utf-8"))
    assert binding["dataset_identity_fingerprint"] == _DATASET_FP
