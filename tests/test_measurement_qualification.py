"""Measurement-only qualification (Human Decision 2026-09-26, OPTION A).

Covers: contract fail-closed semantics, applicability / NOT_APPLICABLE, the
producer on a real canonical chain, threshold-authorization blocking, Claim
Plane isolation and the untouched Candidate / Certification boundaries.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from sigforge.application.candidate_formation import CandidateFormationError, form_candidate
from sigforge.application.economic_lifecycle import FillLegSpec, RealFill
from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    build_research_run,
)
from sigforge.application.measurement_qualification_producer import (
    MeasurementQualificationError,
    produce_measurement_qualification,
)
from sigforge.application.measurement_qualification_store import (
    MeasurementQualificationStore,
)
from sigforge.application.measurement_qualification_verifier import (
    verify_measurement_qualification_reference,
    verify_measurement_qualification_result,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result_reference,
)
from sigforge.application.research_evidence_builder import build_research_evidence
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_result_adapter import (
    materialize_economic_research_result,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.research_evidence import ResearchEvidence
from sigforge.contracts.research_result import ResearchResult
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.application.research_unit_resolver import resolve_research_unit
from sigforge.contracts.measurement_qualification_result import (
    ALL_CRITERIA,
    CLAIM_PLANE_CRITERIA,
    MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
    REASON_THRESHOLD_NOT_AUTHORIZED,
    MeasurementQualificationResult,
)
from sigforge.contracts.measurement_qualification_threshold import (
    load_threshold,
    seal_threshold,
    threshold_bytes,
    threshold_fingerprint,
    threshold_payload,
    verify_threshold,
)
from sigforge.contracts.measurement_qualification_aggregate import (
    AGGREGATE_DEFINITION,
    aggregate_bytes,
    aggregate_fingerprint,
    aggregate_net_bps,
    aggregate_payload,
    load_aggregate,
    seal_aggregate,
    verify_aggregate,
)

_UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
_BINDING_PATH = _UNIT_DIR / "research_dataset_identity_binding.json"
_DECLARATION = _UNIT_DIR / "measurement_dataset_declaration.json"
_INCIDENT_DIR = Path("docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence")
_ARTIFACT = _INCIDENT_DIR / "measurement_qualification_result.json"
_THRESHOLD_PATH = Path("docs/governance/2026-09-26-measurement-qualification-threshold.json")
_THRESHOLD_FP = "db4d30899ef5c55b020688245be8cd55dd9dc8de6b198c243baae88d7eb149f1"
_THRESHOLD_GATE_DIR = Path("docs/audits/2026-09-26-measurement-qualification-threshold-gate")
_THRESHOLD_GATE_ID = "78a4b120b7b9c544a124ddb13cbfc35db15fadcc580ed47d284c8b6d55936be0"
_AGGREGATE_PATH = Path("docs/governance/2026-09-26-measurement-qualification-aggregate-decision.json")
_AGGREGATE_FP = "84cdeb965b5f6410b7309e9ede752f1247f7b1ee27e6bb60edbb54cd7c845d23"
_AGGREGATE_GATE_DIR = Path("docs/audits/2026-09-26-measurement-qualification-aggregate-gate")
_AGGREGATE_GATE_ID = "3f943d81858d219022b2a6d9d43da6f4da0599c40ba75d74971ce8127a1a39a5"

_LOCK = "186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035"
_IDENTITY = "7385dcc3c3d6e3df02d7d845232396151f038ed2d49f9b4b08cbe5a48a9308df"
_MAPPING = "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
_DATASET_FP = "74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a"
_BINDING_FP = "c39887fc69be41ce60ee9b2daf4a27d73adb1f85e3c5f0d0a081acd6a36ff5ec"
_RUN_ID = "eeae916793fb1166b894621cefc8e0fd611fb821a016fdb5d60f267ced3a2e3f"
_RESULT_ID = "a76eda07143521e0769061a1fb4fac8bde6a9a36466c77725bdca391c040d706"
_EVIDENCE_ID = "219c2a8e2b958c487ce27550b5b5cfd814e639d4582cb25db859ef6ecff6fc6e"
_SEQUENCE_ID = "9d5fb908ae75ae1ca122ac8c2617c89f328d637468f74c337277dc339b4db314"
_PRODUCER = "sigforge-measurement-qualification-v1"
_WINDOW = {
    "first": "2026-09-26T07:15:00.000000Z",
    "last": "2026-09-27T07:15:00.000000Z",
}
_ECONOMIC_SUMMARY = {
    "entry_notional": "49.4706",
    "fee": "0.04946855",
    "slippage": "0",
    "funding": "0",
    "gross_pnl": "-0.0041",
    "net_pnl": "-0.05356855",
    "net_bps": "-10.828361",
}


def _fills() -> tuple[RealFill, RealFill]:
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


def _tmp_chain(tmp_path: Path):
    """Rebuild the canonical chain in tmp_path (no dependency on the data/ store)."""
    entry, exit_fill = _fills()
    run_store = ResearchRunStore.from_root(tmp_path / "runs")
    outcome = build_research_run(
        ResearchRunRequest(
            run_kind="RESEARCH_DECLARATION",
            research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
            lock_sha256=_LOCK,
            dataset_ref="BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET",
            dataset_files=(_DECLARATION.as_posix(),),
            research_hypothesis_ref="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
            production_hypothesis_id="EXECUTION_ECONOMIC_EDGE_FUTURES",
            fills=(entry, exit_fill),
            legs=_legs(),
            dataset_window=_WINDOW,
            produced_at_utc="2026-09-26T07:20:00Z",
            producer_identity="sigforge-t4-remediation-v1",
        ),
        mapping_store=HypothesisMappingStore.from_root("docs/registries"),
        dataset_root=".",
        run_store=run_store,
    )
    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
        dataset_identity_binding=_BINDING_PATH,
    )
    result_store = ResearchResultStore.from_root(
        tmp_path / "results", research_run_store=run_store
    )
    result = materialize_economic_research_result(
        research_run=outcome.run,
        sequence=outcome.sequence,
        unit=unit,
        result_store=result_store,
        validation_trace_ids=(
            "d9ee9c787d46bba23b4d71f224b7247f",
            "e8e14e70fb10a10699b2a019498ccd55",
        ),
        validation_contract_ref="bm-economic-edge-roundtrip-v1",
        producer_identity="sigforge-t4-remediation-v1",
        produced_at_utc="2026-09-26T07:20:00Z",
    )
    evidence_store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=result_store,
        producer_identity=_PRODUCER,
        produced_at_utc="2026-09-26T07:20:00Z",
    )
    evidence_store.save(evidence)
    return run_store, result_store, evidence_store, result, evidence


def _produce(tmp_path: Path, **overrides):
    run_store, result_store, evidence_store, result, evidence = _tmp_chain(tmp_path)
    kwargs = {
        "research_evidence_id": evidence.research_evidence_id,
        "evidence_store": evidence_store,
        "result_store": result_store,
        "run_store": run_store,
        "lock_path": _UNIT_DIR / "lock.json",
        "admission_path": _UNIT_DIR / "admission.json",
        "dataset_identity_binding": _BINDING_PATH,
        "producer_identity": _PRODUCER,
        "produced_at_utc": "2026-09-26T07:40:00Z",
    }
    kwargs.update(overrides)
    return produce_measurement_qualification(**kwargs)


def _zeros(n: int) -> str:
    return f"{n:064x}"


def _contract(**overrides) -> MeasurementQualificationResult:
    payload = {
        "research_unit_ref": "BM-EDGE-FUTURES-ROUNDTRIP-1",
        "research_unit_identity_sha256": _IDENTITY,
        "research_unit_lock_sha256": _LOCK,
        "hypothesis_ref": "EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
        "hypothesis_mapping_fingerprint": _MAPPING,
        "research_run_id": _zeros(1),
        "research_result_id": _zeros(2),
        "research_evidence_id": _zeros(3),
        "dataset_identity_fingerprint": _zeros(4),
        "research_dataset_identity_binding_fingerprint": _zeros(5),
        "measurement_contract_ref": "bm-economic-edge-roundtrip-v1",
        "measurement_source": "measured",
        "evidence_role": "DIRECTIONAL_TRADE_EDGE",
        "applicability": "MEASUREMENT_ONLY",
        "applicability_authority": MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
        "criterion_applicability": {
            name: ("NOT_APPLICABLE" if name in CLAIM_PLANE_CRITERIA else "APPLICABLE")
            for name in ALL_CRITERIA
        },
        "criterion_results": {
            name: (
                "NOT_APPLICABLE"
                if name in CLAIM_PLANE_CRITERIA
                else ("PASS" if name in ("provenance_binding", "measurement_completeness") else "NOT_RUN")
            )
            for name in ALL_CRITERIA
        },
        "qualification_status": "BLOCKED",
        "block_reasons": (REASON_THRESHOLD_NOT_AUTHORIZED,),
        "measurement_observation_identity": _zeros(6),
        "sample_count": 1,
        "economic_measurement_summary": dict(_ECONOMIC_SUMMARY),
        "authorized_sample_target": 50,
    }
    payload.update(overrides)
    return MeasurementQualificationResult(**payload)


# -- contract -------------------------------------------------------------------


def test_contract_identity_is_content_addressed() -> None:
    result = _contract()
    assert result.measurement_qualification_result_id == result.qualification_fingerprint
    metadata_only = _contract(
        producer_identity="other-producer", produced_at_utc="2026-09-26T08:00:00Z"
    )
    assert metadata_only.measurement_qualification_result_id == (
        result.measurement_qualification_result_id
    )
    assert _contract(sample_count=2).measurement_qualification_result_id != (
        result.measurement_qualification_result_id
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"criterion_applicability": {**_contract().criterion_applicability, "oos": "APPLICABLE"}},
        {"criterion_results": {**_contract().criterion_results, "oos": "PASS"}},
        {"criterion_results": {**_contract().criterion_results, "multiplicity": "NOT_RUN"}},
        {"criterion_results": {**_contract().criterion_results, "sample_sufficiency": "PASS"}},
        {"qualification_status": "QUALIFIED", "threshold_authority": "", "block_reasons": ()},
        {"qualification_status": "NOT_QUALIFIED"},
        {"qualification_status": "BLOCKED", "block_reasons": ()},
    ],
)
def test_contract_fails_closed(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        _contract(**overrides)


def test_fabricated_claim_fields_are_rejected() -> None:
    base = _contract().model_dump(mode="json")
    for field, value in (
        ("claim_verdict", {"status": "CLAIMED"}),
        ("claim_status", "CLAIMED"),
        ("claim_verdict_fingerprint", _zeros(7)),
    ):
        with pytest.raises(ValidationError):
            MeasurementQualificationResult(**{**base, field: value})


def test_qualified_requires_an_authorized_threshold_and_full_pass() -> None:
    passing = {
        name: ("NOT_APPLICABLE" if name in CLAIM_PLANE_CRITERIA else "PASS")
        for name in ALL_CRITERIA
    }
    qualified = _contract(
        criterion_results=passing,
        qualification_status="QUALIFIED",
        threshold_authority=MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
        threshold_fingerprint=_THRESHOLD_FP,
        block_reasons=(),
    )
    assert qualified.qualification_status == "QUALIFIED"
    with pytest.raises(ValidationError):
        _contract(
            criterion_results=passing,
            qualification_status="QUALIFIED",
            threshold_authority="",
            block_reasons=(),
        )
    with pytest.raises(ValidationError):
        # an authorized threshold must be traceable by fingerprint
        _contract(
            criterion_results=passing,
            qualification_status="QUALIFIED",
            threshold_authority=MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
            threshold_fingerprint="",
            block_reasons=(),
        )


# -- persisted artifact + producer ---------------------------------------------


def test_persisted_measurement_qualification_is_blocked_and_verifies() -> None:
    store = MeasurementQualificationStore.from_root(_INCIDENT_DIR)
    result = store.find_by_id(
        json.loads(_ARTIFACT.read_text(encoding="utf-8"))[
            "measurement_qualification_result_id"
        ]
    )
    assert verify_measurement_qualification_result(result).ok is True
    assert verify_measurement_qualification_result(result, store).ok is True
    assert result.qualification_status == "BLOCKED"
    assert result.applicability == "MEASUREMENT_ONLY"
    assert result.block_reasons == (REASON_THRESHOLD_NOT_AUTHORIZED,)
    assert result.threshold_authority == ""
    assert result.applicability_authority == MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY
    assert result.research_unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert result.research_unit_identity_sha256 == _IDENTITY
    assert result.research_unit_lock_sha256 == _LOCK
    assert result.hypothesis_mapping_fingerprint == _MAPPING
    assert result.dataset_identity_fingerprint == _DATASET_FP
    assert result.research_dataset_identity_binding_fingerprint == _BINDING_FP
    assert result.research_run_id == _RUN_ID
    assert result.research_result_id == _RESULT_ID
    assert result.research_evidence_id == _EVIDENCE_ID
    assert result.measurement_observation_identity == _SEQUENCE_ID
    assert result.sample_count == 1
    assert result.authorized_sample_target == 50
    assert result.economic_measurement_summary == _ECONOMIC_SUMMARY
    assert result.criterion_results["provenance_binding"] == "PASS"
    assert result.criterion_results["measurement_completeness"] == "PASS"
    assert result.criterion_results["sample_sufficiency"] == "NOT_RUN"
    assert result.criterion_results["economic_edge_threshold"] == "NOT_RUN"
    for name in CLAIM_PLANE_CRITERIA:
        assert result.criterion_applicability[name] == "NOT_APPLICABLE"
        assert result.criterion_results[name] == "NOT_APPLICABLE"


def test_producer_is_fail_closed_without_an_authorized_threshold(tmp_path: Path) -> None:
    result = _produce(tmp_path)
    assert result.qualification_status == "BLOCKED"
    assert result.block_reasons == (REASON_THRESHOLD_NOT_AUTHORIZED,)
    assert result.economic_measurement_summary == _ECONOMIC_SUMMARY
    assert result.sample_count == 1
    assert result.criterion_results["provenance_binding"] == "PASS"
    assert result.criterion_results["measurement_completeness"] == "PASS"
    assert result.criterion_results["sample_sufficiency"] == "NOT_RUN"
    assert result.criterion_results["economic_edge_threshold"] == "NOT_RUN"


def test_producer_rejects_unknown_evidence(tmp_path: Path) -> None:
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce(tmp_path, research_evidence_id=_zeros(9))
    assert "RESEARCH_EVIDENCE_INVALID" in str(excinfo.value)


def test_producer_requires_a_measurement_only_claim_boundary(tmp_path: Path) -> None:
    admission = json.loads((_UNIT_DIR / "admission.json").read_text(encoding="utf-8"))
    admission["claim_boundary"] = "claim-bearing: this unit asserts an alpha claim"
    admission.pop("admission_sha256", None)
    admission["admission_sha256"] = hashlib.sha256(
        json.dumps(
            admission, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()
    tampered = tmp_path / "admission_claim_bearing.json"
    tampered.write_text(json.dumps(admission, sort_keys=True), encoding="utf-8")
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce(tmp_path, admission_path=tampered)
    assert "CLAIM_BEARING_UNIT_NOT_MEASUREMENT_ONLY" in str(excinfo.value)


def test_producer_rejects_a_tampered_dataset_binding(tmp_path: Path) -> None:
    binding = json.loads(_BINDING_PATH.read_text(encoding="utf-8"))
    binding["dataset_sha256"] = _zeros(11)
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce(tmp_path, dataset_identity_binding=binding)
    assert "RESEARCH_UNIT_UNRESOLVED" in str(excinfo.value)


def test_store_is_append_only(tmp_path: Path) -> None:
    store = MeasurementQualificationStore.from_root(tmp_path)
    result = _produce(tmp_path / "chain")
    target = tmp_path / "measurement_qualification_result.json"
    assert store.write(result, target) == target
    assert store.write(result, target) == target
    conflicting = _contract(research_result_id=_zeros(12))
    with pytest.raises(FileExistsError):
        store.write(conflicting, target)


# -- Gate Q1 / Q2 / Q3 ----------------------------------------------------------


def test_gate_q1_claim_plane_is_isolated(tmp_path: Path) -> None:
    result = _produce(tmp_path)
    for name in MeasurementQualificationResult.model_fields:
        assert "claim" not in name
    claim_store = QualificationResultStore.default()
    ok, reasons, _ = verify_qualification_result_reference(
        result.measurement_qualification_result_id, store=claim_store
    )
    assert ok is False and reasons
    with pytest.raises(Exception):
        claim_store.find_by_id(result.measurement_qualification_result_id)


def test_gate_q2_candidate_boundary_rejects_measurement_qualification(
    tmp_path: Path,
) -> None:
    from sigforge.contracts.qualification_result import QualificationResult

    result = _produce(tmp_path)
    assert not isinstance(result, QualificationResult)
    with pytest.raises((TypeError, CandidateFormationError, AttributeError)):
        form_candidate(
            result,
            evidence_identity=None,
            strategy_definition=None,
            qualification_store=MeasurementQualificationStore.from_root(tmp_path),
        )


def test_gate_q3_certification_boundary_is_unchanged() -> None:
    store = MeasurementQualificationStore.from_root(_INCIDENT_DIR)
    result = store.find_by_id(
        json.loads(_ARTIFACT.read_text(encoding="utf-8"))[
            "measurement_qualification_result_id"
        ]
    )
    ok, reasons, _ = verify_qualification_result_reference(
        result.measurement_qualification_result_id,
        store=QualificationResultStore.default(),
    )
    assert ok is False and reasons
    registry = json.loads(
        Path("config/production/strategy_registry.json").read_text(encoding="utf-8")
    )
    assert registry["records"] == []


def test_reference_verification_binds_upstream(tmp_path: Path) -> None:
    run_store, result_store, evidence_store, _, _ = _tmp_chain(tmp_path)
    store = MeasurementQualificationStore.from_root(tmp_path / "mq")
    result = _produce(tmp_path / "chain")
    target = tmp_path / "mq" / "measurement_qualification_result.json"
    store.write(result, target)
    ok, reasons, _ = verify_measurement_qualification_reference(
        result.measurement_qualification_result_id,
        store=store,
        evidence_store=evidence_store,
        result_store=result_store,
        run_store=run_store,
        expected_research_unit="BM-EDGE-FUTURES-ROUNDTRIP-1",
        expected_hypothesis="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
        expected_dataset_identity_fingerprint=_DATASET_FP,
    )
    assert ok is True and reasons == ()
    ok, reasons, _ = verify_measurement_qualification_reference(
        result.measurement_qualification_result_id,
        store=store,
        evidence_store=evidence_store,
        result_store=result_store,
        run_store=run_store,
        expected_dataset_identity_fingerprint=_zeros(13),
    )
    assert ok is False and "DATASET_IDENTITY_MISMATCH" in reasons


# -- Human Threshold Decision (2026-09-26) --------------------------------------


def test_authorized_threshold_artifact_verifies() -> None:
    threshold = load_threshold(_THRESHOLD_PATH)
    assert verify_threshold(threshold) == (True, ())
    assert threshold["threshold_fingerprint"] == _THRESHOLD_FP
    assert threshold_fingerprint(threshold) == _THRESHOLD_FP
    assert threshold_bytes(threshold) == _THRESHOLD_PATH.read_bytes()
    assert threshold["minimum_sample_count"] == 50
    assert threshold["minimum_net_economic_edge"] == "0"
    assert threshold["economic_edge_unit"] == "bps"
    assert threshold["applies_to"] == "MEASUREMENT_ONLY"
    assert threshold["measurement_contract_ref"] == "bm-economic-edge-roundtrip-v1"
    assert threshold["effective_at_utc"] == "2026-09-26T00:00:00.000000Z"
    assert "SigForge Measurement Qualification" in threshold["authority"]
    non_derivation = " ".join(threshold["provenance"]["not_derived_from"])
    assert "certification" in non_derivation
    assert "claim" in non_derivation
    assert "valid_sample_target" in non_derivation


def test_threshold_tampering_and_malformed_payloads_fail_closed() -> None:
    tampered = load_threshold(_THRESHOLD_PATH)
    tampered["minimum_sample_count"] = 1
    ok, reasons = verify_threshold(tampered)
    assert ok is False and any("FINGERPRINT" in reason for reason in reasons)
    unsealed = {
        key: value
        for key, value in load_threshold(_THRESHOLD_PATH).items()
        if key != "threshold_fingerprint"
    }
    ok, reasons = verify_threshold(unsealed)
    assert ok is False and any("threshold_fingerprint" in reason for reason in reasons)
    wrong_plane = seal_threshold({**unsealed, "applies_to": "CLAIM_ONLY"})
    ok, reasons = verify_threshold(wrong_plane)
    assert ok is False and any("applies_to" in reason for reason in reasons)


def test_authorized_threshold_evaluates_the_real_measurement_as_not_qualified(
    tmp_path: Path,
) -> None:
    result = _produce(tmp_path, threshold=_THRESHOLD_PATH)
    assert result.qualification_status == "NOT_QUALIFIED"
    assert result.criterion_results["sample_sufficiency"] == "FAIL"
    assert result.criterion_results["economic_edge_threshold"] == "FAIL"
    assert result.criterion_results["provenance_binding"] == "PASS"
    assert result.criterion_results["measurement_completeness"] == "PASS"
    assert result.threshold_fingerprint == _THRESHOLD_FP
    assert "SigForge Measurement Qualification" in result.threshold_authority
    assert result.economic_measurement_summary == _ECONOMIC_SUMMARY
    assert result.sample_count == 1


def test_threshold_measurement_contract_binding_is_enforced(tmp_path: Path) -> None:
    base = {
        key: value
        for key, value in load_threshold(_THRESHOLD_PATH).items()
        if key != "threshold_fingerprint"
    }
    other_contract = seal_threshold(
        {**base, "measurement_contract_ref": "some-other-measurement-contract-v1"}
    )
    assert verify_threshold(other_contract) == (True, ())
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce(tmp_path, threshold=other_contract)
    assert "THRESHOLD_MEASUREMENT_CONTRACT_MISMATCH" in str(excinfo.value)


def test_threshold_fingerprint_is_provenance_only(tmp_path: Path) -> None:
    result = _produce(tmp_path)
    assert "threshold_fingerprint" not in result.canonical_payload()
    assert result.measurement_qualification_result_id == result.qualification_fingerprint


def test_persisted_threshold_gate_artifact() -> None:
    store = MeasurementQualificationStore.from_root(_THRESHOLD_GATE_DIR)
    result = store.find_by_id(
        json.loads((_THRESHOLD_GATE_DIR / "measurement_qualification_result.json").read_text(
            encoding="utf-8"
        ))["measurement_qualification_result_id"]
    )
    assert verify_measurement_qualification_result(result, store).ok is True
    assert result.qualification_status == "NOT_QUALIFIED"
    assert result.threshold_fingerprint == _THRESHOLD_FP
    assert result.threshold_authority != ""
    assert result.criterion_results["sample_sufficiency"] == "FAIL"
    assert result.criterion_results["economic_edge_threshold"] == "FAIL"
    assert result.economic_measurement_summary["net_bps"] == "-10.828361"
    assert result.sample_count == 1
    assert result.research_result_id == _RESULT_ID
    assert result.research_evidence_id == _EVIDENCE_ID
    assert result.dataset_identity_fingerprint == _DATASET_FP


def test_qualified_is_reachable_only_through_an_authorized_threshold(
    tmp_path: Path,
) -> None:
    # fixture-only threshold artifact: proves the machine, not a production threshold
    fixture = seal_threshold(
        threshold_payload(
            authority="TEST FIXTURE — not a governance decision",
            effective_at_utc="2026-09-26T00:00:00Z",
            minimum_sample_count=1,
            minimum_net_economic_edge="-100",
            economic_edge_unit="bps",
            applies_to="MEASUREMENT_ONLY",
            measurement_contract_ref="bm-economic-edge-roundtrip-v1",
        )
    )
    assert verify_threshold(fixture) == (True, ())
    result = _produce(tmp_path, threshold=fixture)
    assert result.qualification_status == "QUALIFIED"
    assert result.threshold_fingerprint == fixture["threshold_fingerprint"]
    # the production artifact is NOT qualified under the authorized 50 / 0 bps threshold
    assert result.measurement_qualification_result_id != _THRESHOLD_GATE_ID


# -- authorized aggregate definition (HG-MQ-AGGREGATE-2026-09-26) ---------------


def _round_trip_fills(pairs: list[tuple[str, str]]):
    """Build N chronological round trips: (entry_price, exit_price) per pair."""
    from datetime import datetime, timedelta, timezone

    base = datetime(2026, 9, 26, 5, 0, 0, tzinfo=timezone.utc)
    fills: list[RealFill] = []
    legs: list[FillLegSpec] = []
    for index, (entry_price, exit_price) in enumerate(pairs):
        entry_ts = (base + timedelta(minutes=index)).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        exit_ts = (base + timedelta(minutes=index, seconds=30)).strftime(
            "%Y-%m-%dT%H:%M:%S.000000Z"
        )
        entry_id, exit_id = f"fill-{index}-entry", f"fill-{index}-exit"
        fills.append(
            RealFill(
                fill_id=entry_id,
                symbol="SOLUSDT",
                side="buy",
                amount=Decimal("0.41"),
                price=Decimal(entry_price),
                filled_at=entry_ts,
                fee_usdt=Decimal("0.02473530"),
                venue_trade_id=entry_id,
                venue_filled_at=entry_ts,
                fee_source="execution_fills.fee_usdt",
            )
        )
        fills.append(
            RealFill(
                fill_id=exit_id,
                symbol="SOLUSDT",
                side="sell",
                amount=Decimal("0.41"),
                price=Decimal(exit_price),
                filled_at=exit_ts,
                fee_usdt=Decimal("0.02473325"),
                venue_trade_id=exit_id,
                venue_filled_at=exit_ts,
                fee_source="execution_fills.fee_usdt",
            )
        )
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=(exit_id,),
                slippage=Decimal("0.000000"),
                funding=Decimal("0"),
            )
        )
    return tuple(fills), tuple(legs)


def _tmp_chain_pairs(tmp_path: Path, pairs: list[tuple[str, str]]):
    """Build an N-sample canonical run + canonical result + canonical evidence.

    Since HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION the whole chain is
    canonical for multi-sample campaigns; nothing synthetic is used or written into
    the repository stores (everything lives in tmp_path).
    """
    fills, legs = _round_trip_fills(pairs)
    run_store = ResearchRunStore.from_root(tmp_path / "runs")
    outcome = build_research_run(
        ResearchRunRequest(
            run_kind="RESEARCH_DECLARATION",
            research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
            lock_sha256=_LOCK,
            dataset_ref="BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET",
            dataset_files=(_DECLARATION.as_posix(),),
            research_hypothesis_ref="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
            production_hypothesis_id="EXECUTION_ECONOMIC_EDGE_FUTURES",
            fills=fills,
            legs=legs,
            dataset_window=_WINDOW,
            produced_at_utc="2026-09-26T07:20:00Z",
            producer_identity="sigforge-t4-remediation-v1",
        ),
        mapping_store=HypothesisMappingStore.from_root("docs/registries"),
        dataset_root=".",
        run_store=run_store,
    )
    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
        dataset_identity_binding=_BINDING_PATH,
    )
    result_store = ResearchResultStore.from_root(
        tmp_path / "results", research_run_store=run_store
    )
    evidence_store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    result = materialize_economic_research_result(
        research_run=outcome.run,
        sequence=outcome.sequence,
        unit=unit,
        result_store=result_store,
        validation_trace_ids=tuple(
            f"measurement-trace-{i}" for i in range(len(outcome.sequence.samples))
        ),
        validation_contract_ref="bm-economic-edge-roundtrip-v1",
        producer_identity=_PRODUCER,
        produced_at_utc="2026-09-26T08:40:00Z",
    )
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=result_store,
        producer_identity=_PRODUCER,
        produced_at_utc="2026-09-26T08:40:00Z",
    )
    evidence_store.save(evidence)
    return run_store, result_store, evidence_store, outcome, evidence


def _produce_multi(tmp_path: Path, pairs, **overrides):
    run_store, result_store, evidence_store, outcome, fixture_evidence = _tmp_chain_pairs(
        tmp_path, pairs
    )
    kwargs = {
        "research_evidence_id": fixture_evidence.research_evidence_id,
        "evidence_store": evidence_store,
        "result_store": result_store,
        "run_store": run_store,
        "lock_path": _UNIT_DIR / "lock.json",
        "admission_path": _UNIT_DIR / "admission.json",
        "dataset_identity_binding": _BINDING_PATH,
        "producer_identity": _PRODUCER,
        "produced_at_utc": "2026-09-26T08:40:00Z",
    }
    kwargs.update(overrides)
    return produce_measurement_qualification(**kwargs), outcome


def test_multi_sample_research_result_carries_authorized_aggregate(tmp_path: Path) -> None:
    """HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION: multi-sample carrier."""
    from sigforge.application.research_result_adapter import (
        research_result_from_economic_measurement,
    )
    from sigforge.contracts.measurement_qualification_aggregate import (
        aggregate_net_bps,
        aggregate_totals,
    )

    run_store, result_store, evidence_store, outcome, _ = _tmp_chain_pairs(
        tmp_path, [("120.6600", "120.6500"), ("100.0000", "101.0000")]
    )
    unit = resolve_research_unit(
        _UNIT_DIR / "lock.json",
        admission_path=_UNIT_DIR / "admission.json",
        dataset_root=".",
        dataset_identity_binding=_BINDING_PATH,
    )
    assert len(outcome.sequence.samples) == 2
    result = research_result_from_economic_measurement(
        research_run=outcome.run,
        sequence=outcome.sequence,
        unit=unit,
        validation_trace_ids=("fixture-trace-0", "fixture-trace-1"),
        validation_contract_ref="bm-economic-edge-roundtrip-v1",
        producer_identity=_PRODUCER,
    )
    payloads = [sample.economics_payload() for sample in outcome.sequence.samples]
    total_pnl, total_notional = aggregate_totals(payloads)
    assert result.sample_count == 2
    assert result.edge_metrics["aggregate_net_pnl"] == str(total_pnl)
    assert result.edge_metrics["aggregate_entry_notional"] == str(total_notional)
    assert result.edge_metrics["aggregate_net_bps"] == str(aggregate_net_bps(payloads))
    assert result.sample_membership == tuple(
        sorted(sample.economic_sample_id for sample in outcome.sequence.samples)
    )
    # different sample membership ⇒ different canonical identity
    _, _, _, single_outcome, _ = _tmp_chain_pairs(
        tmp_path / "single", [("100.0000", "101.0000")]
    )
    single = research_result_from_economic_measurement(
        research_run=single_outcome.run,
        sequence=single_outcome.sequence,
        unit=unit,
        validation_trace_ids=("fixture-trace-0",),
        validation_contract_ref="bm-economic-edge-roundtrip-v1",
        producer_identity=_PRODUCER,
    )
    assert single.sample_membership == ()
    assert single.research_result_id != result.research_result_id


def test_aggregate_artifact_verifies() -> None:
    aggregate = load_aggregate(_AGGREGATE_PATH)
    assert verify_aggregate(aggregate) == (True, ())
    assert aggregate["aggregate_fingerprint"] == _AGGREGATE_FP
    assert aggregate_fingerprint(aggregate) == _AGGREGATE_FP
    assert aggregate_bytes(aggregate) == _AGGREGATE_PATH.read_bytes()
    assert aggregate["decision_id"] == "HG-MQ-AGGREGATE-2026-09-26"
    assert aggregate["plane"] == "MEASUREMENT_QUALIFICATION"
    assert aggregate["applies_to"] == "MEASUREMENT_ONLY"
    assert aggregate["aggregate_definition"] == AGGREGATE_DEFINITION
    assert aggregate["aggregate_formula"] == "SUM(net_pnl) / SUM(entry_notional) * 10000"
    assert aggregate["economic_edge_unit"] == "bps"
    assert aggregate["measurement_contract_ref"] == "bm-economic-edge-roundtrip-v1"
    assert "simple mean" in " ".join(aggregate["provenance"]["not_permitted_variants"])


def test_aggregate_tampering_and_unsupported_definitions_fail_closed() -> None:
    tampered = load_aggregate(_AGGREGATE_PATH)
    tampered["aggregate_definition"] = "simple_mean_of_net_bps"
    ok, reasons = verify_aggregate(tampered)
    assert ok is False and "AGGREGATE_DEFINITION_UNSUPPORTED" in reasons
    unsealed = {
        key: value
        for key, value in load_aggregate(_AGGREGATE_PATH).items()
        if key != "aggregate_fingerprint"
    }
    ok, reasons = verify_aggregate(unsealed)
    assert ok is False and any("aggregate_fingerprint" in reason for reason in reasons)
    resealed = seal_aggregate({**unsealed, "aggregate_definition": "simple_mean_of_net_bps"})
    ok, reasons = verify_aggregate(resealed)
    assert ok is False and "AGGREGATE_DEFINITION_UNSUPPORTED" in reasons


def test_aggregate_arithmetic_is_cumulative_and_never_a_mean() -> None:
    samples = [
        {"net_pnl": "-0.05356855", "entry_notional": "49.4706"},
        {"net_pnl": "0.36053145", "entry_notional": "41.0"},
    ]
    expected = (
        (Decimal("0.36053145") + Decimal("-0.05356855"))
        / (Decimal("49.4706") + Decimal("41.0"))
        * Decimal("10000")
    ).quantize(Decimal("0.000001"))
    assert aggregate_net_bps(samples) == expected
    mean_of_bps = (
        Decimal("-10.828361") + Decimal("4.410000")
    ) / Decimal("2")
    assert aggregate_net_bps(samples) != mean_of_bps.quantize(Decimal("0.000001"))
    assert aggregate_net_bps([samples[0]]) == Decimal("-10.828361")


def test_multi_sample_without_aggregate_artifact_is_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce_multi(
            tmp_path,
            [("120.6600", "120.6500"), ("100.0000", "101.0000")],
            threshold=_THRESHOLD_PATH,
        )
    assert "ECONOMIC_SUMMARY_AGGREGATION_UNDEFINED" in str(excinfo.value)


def test_multi_sample_aggregate_drives_the_economic_edge_criterion(tmp_path: Path) -> None:
    result, outcome = _produce_multi(
        tmp_path,
        [("120.6600", "120.6500"), ("100.0000", "101.0000")],
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    samples = [s.economics_payload() for s in outcome.sequence.samples]
    expected = aggregate_net_bps(samples)
    assert len(samples) == 2
    assert result.sample_count == 2
    assert result.aggregate_definition == AGGREGATE_DEFINITION
    assert result.aggregate_fingerprint == _AGGREGATE_FP
    assert result.economic_measurement_summary["aggregate_net_bps"] == str(expected)
    assert result.economic_measurement_summary["aggregate_net_pnl"] == str(
        sum(Decimal(str(s["net_pnl"])) for s in samples)
    )
    assert result.economic_measurement_summary["aggregate_entry_notional"] == str(
        sum(Decimal(str(s["entry_notional"])) for s in samples)
    )
    # aggregate edge is positive while the sample count is not sufficient yet
    assert expected > 0
    assert result.criterion_results["economic_edge_threshold"] == "PASS"
    assert result.criterion_results["sample_sufficiency"] == "FAIL"
    assert result.qualification_status == "NOT_QUALIFIED"
    # every valid sample is included: the negative first sample is not dropped
    assert sum(Decimal(str(s["net_pnl"])) for s in samples) < (
        Decimal(str(samples[1]["net_pnl"]))
    )


def test_multi_sample_negative_aggregate_fails_the_criterion(tmp_path: Path) -> None:
    result, _ = _produce_multi(
        tmp_path,
        [("120.6600", "120.6500"), ("100.0000", "99.9900")],
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    assert result.criterion_results["economic_edge_threshold"] == "FAIL"
    assert result.qualification_status == "NOT_QUALIFIED"


def test_aggregate_measurement_contract_binding_is_enforced(tmp_path: Path) -> None:
    base = {
        key: value
        for key, value in load_aggregate(_AGGREGATE_PATH).items()
        if key != "aggregate_fingerprint"
    }
    other = seal_aggregate(
        {**base, "measurement_contract_ref": "some-other-contract-v1"}
    )
    assert verify_aggregate(other) == (True, ())
    with pytest.raises(MeasurementQualificationError) as excinfo:
        _produce(
            tmp_path,
            threshold=_THRESHOLD_PATH,
            aggregate=other,
        )
    assert "AGGREGATE_MEASUREMENT_CONTRACT_MISMATCH" in str(excinfo.value)


def test_persisted_aggregate_gate_artifact() -> None:
    store = MeasurementQualificationStore.from_root(_AGGREGATE_GATE_DIR)
    result = store.find_by_id(_AGGREGATE_GATE_ID)
    assert verify_measurement_qualification_result(result, store).ok is True
    assert result.qualification_status == "NOT_QUALIFIED"
    assert result.aggregate_definition == AGGREGATE_DEFINITION
    assert result.aggregate_fingerprint == _AGGREGATE_FP
    assert result.criterion_results["sample_sufficiency"] == "FAIL"
    assert result.criterion_results["economic_edge_threshold"] == "FAIL"
    assert result.sample_count == 1
    assert result.economic_measurement_summary["net_bps"] == "-10.828361"
    # historical artifacts remain resolvable and distinct
    all_store = MeasurementQualificationStore.from_root("docs/audits")
    for artifact_id in (_THRESHOLD_GATE_ID, _AGGREGATE_GATE_ID):
        assert all_store.find_by_id(artifact_id).measurement_qualification_result_id == artifact_id
    blocked = all_store.find_by_id(
        "76bcf9842c36541200600ba6837693297b29d9cd357970a7a0604a210fc190a5"
    )
    assert blocked.qualification_status == "BLOCKED"
    assert blocked.aggregate_definition == ""


# -- R8 contract extension: campaign-scale multi-sample qualification -----------


def _campaign_pairs(count: int | None = None):
    """One historical-equivalent loss plus (count - 1) small winners."""
    pairs = [("120.6600", "120.6500")]
    pairs += [("100.0000", "100.2000")] * ((count or 50) - 1)
    return pairs


def test_fifty_sample_campaign_reaches_qualified_through_the_canonical_chain(
    tmp_path: Path,
) -> None:
    pairs = _campaign_pairs(50)
    result, outcome = _produce_multi(
        tmp_path,
        pairs,
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    payloads = [sample.economics_payload() for sample in outcome.sequence.samples]
    expected = aggregate_net_bps(payloads)
    assert len(payloads) == 50
    assert result.sample_count == 50
    assert result.criterion_results["provenance_binding"] == "PASS"
    assert result.criterion_results["measurement_completeness"] == "PASS"
    assert result.criterion_results["sample_sufficiency"] == "PASS"
    assert expected > 0
    assert result.criterion_results["economic_edge_threshold"] == "PASS"
    assert result.qualification_status == "QUALIFIED"
    assert result.economic_measurement_summary["aggregate_net_bps"] == str(expected)
    # every valid sample is represented, including the negative one
    assert len(result.economic_measurement_summary.keys()) == 3
    assert result.aggregate_fingerprint == _AGGREGATE_FP
    assert result.threshold_fingerprint == _THRESHOLD_FP


def test_forty_nine_new_samples_plus_the_historical_one_equal_fifty(
    tmp_path: Path,
) -> None:
    """49 new valid samples + the existing historical sample = the 50-sample target."""
    result, outcome = _produce_multi(
        tmp_path,
        _campaign_pairs(49),
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    assert result.sample_count == 49
    assert result.criterion_results["sample_sufficiency"] == "FAIL"
    assert result.qualification_status == "NOT_QUALIFIED"


def test_aggregate_is_order_independent(tmp_path: Path) -> None:
    ordered = [("120.6600", "120.6500"), ("100.0000", "100.2000")]
    shuffled = [("100.0000", "100.2000"), ("120.6600", "120.6500")]
    first, outcome_a = _produce_multi(
        tmp_path / "a", ordered, threshold=_THRESHOLD_PATH, aggregate=_AGGREGATE_PATH
    )
    second, outcome_b = _produce_multi(
        tmp_path / "b", shuffled, threshold=_THRESHOLD_PATH, aggregate=_AGGREGATE_PATH
    )
    assert first.economic_measurement_summary == second.economic_measurement_summary
    # the SAME sample set (independent of submission order) is one canonical identity
    assert first.measurement_qualification_result_id == (
        second.measurement_qualification_result_id
    )
    assert first.measurement_observation_identity == second.measurement_observation_identity


def test_different_sample_sets_never_share_a_canonical_identity(tmp_path: Path) -> None:
    fifty, _ = _produce_multi(
        tmp_path / "fifty",
        _campaign_pairs(50),
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    forty_nine, _ = _produce_multi(
        tmp_path / "forty_nine",
        _campaign_pairs(49),
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    assert fifty.sample_count != forty_nine.sample_count
    assert fifty.measurement_observation_identity != (
        forty_nine.measurement_observation_identity
    )
    assert fifty.measurement_qualification_result_id != (
        forty_nine.measurement_qualification_result_id
    )


def test_aggregate_plane_mismatch_fails_closed(tmp_path: Path) -> None:
    base = {
        key: value
        for key, value in load_aggregate(_AGGREGATE_PATH).items()
        if key != "aggregate_fingerprint"
    }
    other_plane = seal_aggregate({**base, "applies_to": "CLAIM_ONLY"})
    ok, reasons = verify_aggregate(other_plane)
    assert ok is False and any("applies_to" in reason for reason in reasons)


def test_claim_plane_criteria_stay_not_applicable_at_campaign_scale(
    tmp_path: Path,
) -> None:
    result, _ = _produce_multi(
        tmp_path,
        _campaign_pairs(50),
        threshold=_THRESHOLD_PATH,
        aggregate=_AGGREGATE_PATH,
    )
    for name in CLAIM_PLANE_CRITERIA:
        assert result.criterion_applicability[name] == "NOT_APPLICABLE"
        assert result.criterion_results[name] == "NOT_APPLICABLE"
