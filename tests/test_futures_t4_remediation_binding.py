"""T4 REMEDIATION materialization + explicit dataset-identity binding (P2 = alpha).

Human Decision 2026-09-26: Decision A (new dataset window), Decision B = APPROVE
(T4 remediation), P2 = alpha (the new canonical chain consumes an explicit binding).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    lock_dataset_fingerprint_is_not_byte_identity,
    verify_dataset_identity,
)
from sigforge.application.economic_lifecycle import FillLegSpec, RealFill
from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    build_research_run,
)
from sigforge.application.research_dataset_identity_binding import (
    binding_bytes,
    binding_fingerprint,
    load_binding,
    verify_binding,
)
from sigforge.application.research_evidence_builder import build_research_evidence
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_result_adapter import (
    materialize_economic_research_result,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.application.research_unit_resolver import (
    ResearchUnitResolutionError,
    resolve_research_unit,
)
from sigforge.contracts.bootstrap_measurement_dataset import (
    canonical_scope,
    dataset_declaration_bytes,
    dataset_declaration_fingerprint,
    verify_dataset_declaration,
)

_UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
_DECLARATION = _UNIT_DIR / "measurement_dataset_declaration.json"
_IDENTITY_RECORD = _UNIT_DIR / "dataset_identity.json"
_BINDING = _UNIT_DIR / "research_dataset_identity_binding.json"
_MEASUREMENT_DECLARATION = _UNIT_DIR / "dataset_declaration.json"

_LOCK = "186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035"
_LEGACY_METADATA_FP = "22fb7115dc97107f250765030d7042275f817affdf91b2a8a9a7efc8033d3a42"
_MEASUREMENT_PLANE_FP = "6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d"
_MAPPING = "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
_DATASET_REF = "BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET"
_DECL_FP = "fc69bca9911d6a87367121f0bbc70f0877c1b5d34a97c655e1e82e05a7e4e6e2"
_DATASET_SHA = "0ca3a4bd6b19bb8d9b2bfaf7bd41f6990e6bd4937d3662ce8dd78365b1287dc3"
_DATASET_FP = "74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a"
_WINDOW = {
    "first": "2026-09-26T07:15:00.000000Z",
    "last": "2026-09-27T07:15:00.000000Z",
}
_PRODUCER = "sigforge-t4-remediation-v1"
_TRACES = (
    "d9ee9c787d46bba23b4d71f224b7247f",
    "e8e14e70fb10a10699b2a019498ccd55",
)


def _declaration() -> dict:
    return json.loads(_DECLARATION.read_text(encoding="utf-8"))


def _fills() -> tuple[RealFill, RealFill]:
    """The two REAL_EXCHANGE_FILL rows already recorded by HG-1 Attempt #5."""
    return (
        RealFill(
            fill_id="3554309553",
            symbol="SOLUSDT",
            side="buy",
            amount=Decimal("0.41"),
            price=Decimal("120.6600"),
            filled_at="2026-09-26T05:50:39.278000Z",
            fee_usdt=Decimal("0.02473530"),
            venue_trade_id="3554309553",
            venue_filled_at="2026-09-26T05:50:39.278000Z",
            fee_source="execution_fills.fee_usdt",
            arrival_bbo_observation_id="d9ee9c787d46bba23b4d71f224b7247f",
            arrival_bbo_received_at="2026-09-26T05:50:40.200650Z",
        ),
        RealFill(
            fill_id="3554309558",
            symbol="SOLUSDT",
            side="sell",
            amount=Decimal("0.41"),
            price=Decimal("120.6500"),
            filled_at="2026-09-26T05:50:40.969000Z",
            fee_usdt=Decimal("0.02473325"),
            venue_trade_id="3554309558",
            venue_filled_at="2026-09-26T05:50:40.969000Z",
            fee_source="execution_fills.fee_usdt",
            arrival_bbo_observation_id="e8e14e70fb10a10699b2a019498ccd55",
            arrival_bbo_received_at="2026-09-26T05:50:41.860408Z",
        ),
    )


def _legs() -> tuple[FillLegSpec, ...]:
    return (
        FillLegSpec(
            entry_fill_ids=("3554309553",),
            exit_fill_ids=("3554309558",),
            slippage=Decimal("0.000000"),
            funding=Decimal("0"),
        ),
    )


# -- T4 remediation declaration -------------------------------------------------


def test_declaration_is_canonical_and_carries_the_governance_window() -> None:
    payload = _declaration()
    ok, reasons = verify_dataset_declaration(payload)
    assert ok is True, reasons
    assert dataset_declaration_bytes(payload) == _DECLARATION.read_bytes()
    assert dataset_declaration_fingerprint(payload) == _DECL_FP
    assert payload["canonical_scope"] == canonical_scope(
        window_start=_WINDOW["first"],
        window_end=_WINDOW["last"],
        symbol_allowlist=["SOLUSDT"],
        maximum_notional="50",
        maximum_capital="50",
    )
    provenance = payload["dataset_provenance"]
    decision = provenance["dataset_window_decision"]
    assert (decision["start_utc"], decision["end_utc"]) == (
        "2026-09-26T07:15:00Z",
        "2026-09-27T07:15:00Z",
    )
    assert "newly defined by governance" in decision["basis"]
    assert provenance["remediation"]["original_t4_status"] == "NOT_EXECUTED"
    assert provenance["remediation"]["produced_by"] == "REMEDIATION"
    assert provenance["gate1_dataset_declaration_fingerprint"] == _MEASUREMENT_PLANE_FP


def test_declaration_carries_no_post_measurement_identity() -> None:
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


def test_dataset_identity_is_byte_level_and_never_conflated() -> None:
    record = json.loads(_IDENTITY_RECORD.read_text(encoding="utf-8"))
    identity = build_dataset_identity(
        dataset_ref=_DATASET_REF,
        files=[_DECLARATION.as_posix()],
        lock_sha256=_LOCK,
        root=".",
        dataset_window=record["dataset_window"],
    )
    assert identity.dataset_sha256 == _DATASET_SHA
    assert identity.dataset_identity_fingerprint == _DATASET_FP
    assert verify_dataset_identity(identity, root=".") == (True, ())
    assert record["dataset_sha256"] == _DATASET_SHA
    assert record["dataset_identity_fingerprint"] == _DATASET_FP
    assert record["declaration_fingerprint"] == _DECL_FP
    assert _DATASET_FP not in {_LEGACY_METADATA_FP, _MEASUREMENT_PLANE_FP}
    assert lock_dataset_fingerprint_is_not_byte_identity(
        _LEGACY_METADATA_FP, identity
    ) == (True, "")
    assert record["original_t4_status"] == "NOT_EXECUTED"


# -- explicit binding -----------------------------------------------------------


def test_binding_verifies_and_links_the_whole_chain() -> None:
    binding = load_binding(_BINDING)
    assert verify_binding(binding, root=".") == (True, ())
    assert binding["binding_fingerprint"] == binding_fingerprint(binding)
    assert binding_bytes(binding) == _BINDING.read_bytes()
    assert binding["research_dataset_declaration_fingerprint"] == _DECL_FP
    assert binding["research_dataset_identity_fingerprint"] == _DATASET_FP
    assert binding["hypothesis_mapping_fingerprint"] == _MAPPING
    assert binding["research_unit_lock_sha256"] == _LOCK
    assert binding["dataset_sha256"] == _DATASET_SHA
    assert binding["dataset_files"][0]["path"] == _DECLARATION.as_posix()
    assert binding["measurement_dataset_declaration_fingerprint"] == _MEASUREMENT_PLANE_FP
    measurement = json.loads(_MEASUREMENT_DECLARATION.read_text(encoding="utf-8"))
    assert measurement["dataset_identity_fingerprint"] == _MEASUREMENT_PLANE_FP


@pytest.mark.parametrize(
    "field,value",
    [
        ("research_dataset_identity_fingerprint", "0" * 64),
        ("dataset_sha256", "1" * 64),
        ("procedure_identity", "2" * 64),
        ("measurement_dataset_declaration_fingerprint", "3" * 64),
    ],
)
def test_binding_tampering_is_fail_closed(field: str, value: str) -> None:
    binding = load_binding(_BINDING)
    binding[field] = value
    ok, reasons = verify_binding(binding, root=".")
    assert ok is False and reasons


def test_registry_active_mapping_matches_the_binding() -> None:
    records = [
        record
        for record in HypothesisMappingStore.from_root("docs/registries").records()
        if record.research_unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    ]
    assert len(records) == 1
    assert records[0].status == "ACTIVE"
    assert records[0].mapping_fingerprint == _MAPPING


# -- P2 = alpha resolution ------------------------------------------------------


def test_resolver_alpha_resolves_the_byte_level_dataset_identity() -> None:
    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
        dataset_identity_binding=_BINDING,
    )
    assert unit.dataset_declaration_fingerprint == _DATASET_FP
    assert unit.research_unit_lock_sha256 == _LOCK


def test_resolver_without_binding_keeps_the_legacy_metadata_fingerprint() -> None:
    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
    )
    assert unit.dataset_declaration_fingerprint == _LEGACY_METADATA_FP


def test_resolver_rejects_a_tampered_binding() -> None:
    binding = load_binding(_BINDING)
    binding["research_dataset_identity_fingerprint"] = "0" * 64
    with pytest.raises(ResearchUnitResolutionError) as excinfo:
        resolve_research_unit(
            _UNIT_DIR / "lock.json",
            admission_path=_UNIT_DIR / "admission.json",
            dataset_root=".",
            dataset_identity_binding=binding,
        )
    assert "DATASET_IDENTITY_BINDING_INVALID" in str(excinfo.value)


def test_resolver_rejects_a_binding_for_another_unit() -> None:
    binding = load_binding(_BINDING)
    binding["research_unit_ref"] = "BM-EDGE-ROUNDTRIP-1"
    ok, reasons = verify_binding(binding, root=".")
    assert ok is False and reasons


# -- Run / Result / Evidence ----------------------------------------------------


def test_run_result_and_evidence_reproduce_the_recorded_measurement(
    tmp_path: Path,
) -> None:
    entry, exit_fill = _fills()
    run_store = ResearchRunStore.from_root(tmp_path / "runs")
    outcome = build_research_run(
        ResearchRunRequest(
            run_kind="RESEARCH_DECLARATION",
            research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
            lock_sha256=_LOCK,
            dataset_ref=_DATASET_REF,
            dataset_files=(_DECLARATION.as_posix(),),
            research_hypothesis_ref="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
            production_hypothesis_id="EXECUTION_ECONOMIC_EDGE_FUTURES",
            fills=(entry, exit_fill),
            legs=_legs(),
            dataset_window=_WINDOW,
            produced_at_utc="2026-09-26T07:20:00Z",
            producer_identity=_PRODUCER,
        ),
        mapping_store=HypothesisMappingStore.from_root("docs/registries"),
        dataset_root=".",
        run_store=run_store,
    )
    run, sequence = outcome.run, outcome.sequence
    assert run.dataset_identity.dataset_identity_fingerprint == _DATASET_FP
    assert run.hypothesis_identity.mapping_fingerprint == _MAPPING
    sample = sequence.samples[0]
    assert sample.state == "COMPLETE"
    assert sample.entry_notional == Decimal("49.470600")
    assert sample.fee == Decimal("0.04946855")
    assert sample.net_bps == Decimal("-10.828361")

    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
        dataset_identity_binding=_BINDING,
    )
    result_store = ResearchResultStore.from_root(
        tmp_path / "results", research_run_store=run_store
    )
    result = materialize_economic_research_result(
        research_run=run,
        sequence=sequence,
        unit=unit,
        result_store=result_store,
        validation_trace_ids=_TRACES,
        validation_contract_ref="bm-economic-edge-roundtrip-v1",
        producer_identity=_PRODUCER,
        produced_at_utc="2026-09-26T07:20:00Z",
    )
    assert result.measurement_status == "MEASURED"
    assert result.sample_count == 1
    assert result.dataset_identity_fingerprint == _DATASET_FP
    assert result.edge_metrics["net_bps"] == "-10.828361"
    assert (
        result_store.find_by_id(result.research_result_id).canonical_payload()
        == result.canonical_payload()
    )

    evidence = build_research_evidence(
        result.research_result_id,
        result_store=result_store,
        producer_identity=_PRODUCER,
        produced_at_utc="2026-09-26T07:20:00Z",
    )
    evidence_store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    stored_path = evidence_store.save(evidence)
    assert stored_path.is_file()
    assert evidence.research_result_id == result.research_result_id
    assert evidence.dataset_identity_fingerprint == _DATASET_FP
    assert (
        evidence_store.find_by_id(evidence.research_evidence_id).canonical_payload()
        == evidence.canonical_payload()
    )
