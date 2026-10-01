"""K-QR-01..14: canonical QualificationResult contract, store, verifier, authority.

TDD contract tests (HG-QR-01..11). Fixture artifacts are test-only and never
production evidence.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.application.qualification_result_store import (
    QualificationResultStore,
    QualificationResultStoreError,
)
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
    verify_qualification_result_reference,
)
from sigforge.application.research_certification import (
    evaluate_evidence_package,
)
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.qualification_result import QualificationResult
from tests.certauth_helpers import canonical_substrate, hex64


def _artifact(tmp_path: Path, name: str, content: str = "artifact") -> tuple[str, str]:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return str(path), sha


def _artifacts(tmp_path, *, missing: tuple[str, ...] = ()) -> dict:
    out = {}
    for name in ("oos", "robustness", "replication", "multiplicity"):
        if name in missing:
            continue
        ref, sha = _artifact(tmp_path, f"{name}.json")
        out[name] = (ref, sha)
    return out


def _produce(tmp_path, **overrides):
    if "criterion_artifacts" not in overrides:
        overrides["criterion_artifacts"] = _artifacts(tmp_path)
    kwargs = dict(
        research_unit_ref="unit-qr",
        research_unit_identity_sha256=hex64("identity"),
        research_unit_lock_sha256=hex64("lock"),
        hypothesis_ref="H-QR",
        evaluation_contract_ref="contract-qr",
        claim_verdict_fingerprint=hex64("claim"),
        claim_status="CLAIMED",
        producer_identity="test-producer",
    )
    kwargs.update(overrides)
    return build_qualification_result(**kwargs)


def _substrate(tmp_path, **overrides):
    """The canonical HG-13 substrate the certification entry now requires."""
    kwargs = dict(
        unit="unit-qr",
        production_hypothesis_id="H-QR",
        sample_count=60,
        trace_id="trace-qr",
    )
    kwargs.update(overrides)
    return canonical_substrate(tmp_path, **kwargs)


def _package(
    substrate, result: QualificationResult, **overrides
) -> EvidencePackage:
    base = dict(
        research_run_id=substrate.run.research_run_id,
        hypothesis_id=substrate.run.hypothesis_identity.production_hypothesis_id,
        candidate_id="cand-qr",
        preregistration_lock_sha256=substrate.run.lock_sha256,
        measurement_source="measured",
        window_returns_source="certauth-entry-fixture-v1",
        alpha_validation_trace_ids=(substrate.trace_id,),
        dataset_fingerprint=(
            substrate.run.dataset_identity.dataset_identity_fingerprint
        ),
        evidence_gate_passed=True,
        sample_count=substrate.sample_count,
        net_edge_bps=33.0,
        net_ci_low_bps=25.0,
        horizon=substrate.horizon,
        research_unit_id=substrate.run.research_unit_ref,
        evaluation_contract_ref="contract-qr",
        qualification_result_ref=result.result_id,
        producer_identity="test",
        qualification_criteria_claims={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
    )
    base.update(overrides)
    return EvidencePackage(**base)


# K-QR-01: canonical schema constructible
def test_qr_01_schema_constructible(tmp_path) -> None:
    result = _produce(tmp_path)
    assert result is not None
    # VS-02M wiring policy: `oos` is owned by the claim verdict (CLAIMED here, artifact intact),
    # while robustness / replication / multiplicity carry no declared verdict, no verification
    # record and no governance object — so QUALIFIED is not reachable from these fixtures.
    assert result.qualification_status == "NOT_QUALIFIED"
    assert result.research_unit_ref == "unit-qr"
    assert result.criterion_results["oos"] == "PASS"
    for name in ("robustness", "replication", "multiplicity"):
        assert result.criterion_results[name] == "NOT_RUN"


# K-QR-02: fingerprint deterministic; content change changes it
def test_qr_02_fingerprint_deterministic(tmp_path) -> None:
    a = _produce(tmp_path)
    b = _produce(tmp_path)
    assert a.result_id == b.result_id
    other = _produce(tmp_path, hypothesis_ref="H-OTHER")
    assert other.result_id != a.result_id


# K-QR-03: identity independent of dict order / serialization form
def test_qr_03_order_independent(tmp_path) -> None:
    a = _produce(tmp_path)
    raw = json.dumps(a.model_dump(mode="json"), indent=4)
    restored = QualificationResult.model_validate(json.loads(raw))
    assert restored.result_id == a.result_id


# K-QR-04: append-only store
def test_qr_04_store_append_only(tmp_path) -> None:
    result = _produce(tmp_path)
    store = QualificationResultStore([tmp_path])
    target = tmp_path / "qualification_result.json"
    store.write(result, target)
    first = target.read_text(encoding="utf-8")
    store.write(result, target)  # idempotent
    assert target.read_text(encoding="utf-8") == first
    tampered = result.model_copy(update={"producer_identity": "other"})
    with pytest.raises(FileExistsError):
        store.write(tampered, target)


def test_store_missing_id_fails_closed(tmp_path) -> None:
    store = QualificationResultStore([tmp_path])
    with pytest.raises(QualificationResultStoreError):
        store.find_by_id("f" * 64)


def test_store_private_schema_invisible(tmp_path) -> None:
    (tmp_path / "qualification_result.json").write_text(
        json.dumps({"qualification": "self declared"}), encoding="utf-8"
    )
    store = QualificationResultStore([tmp_path])
    with pytest.raises(QualificationResultStoreError):
        store.find_by_id("f" * 64)


# K-QR-05: missing required artifact -> criterion NOT_RUN, overall fail-closed
def test_qr_05_missing_artifact_not_run(tmp_path) -> None:
    result = _produce(tmp_path, criterion_artifacts=_artifacts(tmp_path, missing=("oos",)))
    assert result.criterion_results["oos"] == "NOT_RUN"
    assert result.qualification_status != "QUALIFIED"


# K-QR-06: unlocked research unit cannot QUALIFY
def test_qr_06_unlocked_unit_cannot_qualify(tmp_path) -> None:
    result = _produce(tmp_path, research_unit_lock_sha256="")
    assert result.research_unit_lock_sha256 == ""
    assert result.qualification_status != "QUALIFIED"


# K-QR-07..10: each missing criterion -> NOT_RUN, overall != QUALIFIED
@pytest.mark.parametrize("missing", ["oos", "robustness", "replication", "multiplicity"])
def test_qr_07_10_missing_criterion_not_run(tmp_path, missing) -> None:
    result = _produce(
        tmp_path, criterion_artifacts=_artifacts(tmp_path, missing=(missing,))
    )
    assert result.criterion_results[missing] == "NOT_RUN"
    assert result.qualification_status != "QUALIFIED"


def test_tampered_artifact_fails_closed(tmp_path) -> None:
    artifacts = _artifacts(tmp_path)
    # tamper the artifact AFTER its sha256 was bound
    (tmp_path / "oos.json").write_text("tampered", encoding="utf-8")
    result = _produce(tmp_path, criterion_artifacts=artifacts)
    assert result.criterion_results["oos"] == "FAIL"
    assert result.qualification_status != "QUALIFIED"


def test_claim_not_claimed_cannot_qualify(tmp_path) -> None:
    result = _produce(tmp_path, claim_status="NOT_CLAIMED")
    assert result.qualification_status == "NOT_QUALIFIED"


def test_claim_insufficient_maps_to_insufficient(tmp_path) -> None:
    result = _produce(
        tmp_path,
        claim_status="INSUFFICIENT",
        criterion_artifacts=_artifacts(tmp_path, missing=("oos",)),
    )
    assert result.qualification_status == "INSUFFICIENT"


# K-QR-11: tampered persisted result fails fingerprint verification
def test_qr_11_tampered_result_fails_verification(tmp_path) -> None:
    result = _produce(tmp_path)
    store = QualificationResultStore([tmp_path])
    target = tmp_path / "qualification_result.json"
    store.write(result, target)
    doc = json.loads(target.read_text(encoding="utf-8"))
    # tamper persisted content AFTER persistence
    doc["result"]["hypothesis_ref"] = "H-TAMPERED"
    target.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    # the ORIGINAL ref no longer resolves to a self-consistent artifact:
    # tampered content recomputes to a different result_id -> NOT_FOUND
    ok, reasons, _loaded = verify_qualification_result_reference(
        result.result_id,
        store=store,
        expected_research_unit="unit-qr",
        expected_hypothesis="H-QR",
    )
    assert ok is False
    assert reasons


# K-QR-12/13/14: wrong unit / hypothesis / fake ref -> certification fail-closed
def test_qr_12_wrong_research_unit_fail_closed(tmp_path) -> None:
    result = _produce(tmp_path)
    store = QualificationResultStore([tmp_path])
    store.write(result, tmp_path / "qualification_result.json")
    substrate = _substrate(tmp_path)
    package = _package(substrate, result, research_unit_id="unit-OTHER")
    decision = evaluate_evidence_package(
        package, qualification_store=store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["oos"] == "NOT_RUN"


def test_qr_13_wrong_hypothesis_fail_closed(tmp_path) -> None:
    result = _produce(tmp_path)
    store = QualificationResultStore([tmp_path])
    store.write(result, tmp_path / "qualification_result.json")
    # the package's canonical hypothesis (H-OTHER) is not the qualification
    # result's hypothesis (H-QR)
    substrate = _substrate(tmp_path, production_hypothesis_id="H-OTHER")
    package = _package(substrate, result, hypothesis_id="H-OTHER")
    decision = evaluate_evidence_package(
        package, qualification_store=store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"


def test_qr_14_fake_ref_fail_closed(tmp_path) -> None:
    store = QualificationResultStore([tmp_path])
    # ref format-valid but no artifact exists
    substrate = _substrate(tmp_path)
    package = _package(
        substrate, type("R", (), {"result_id": "f" * 64})()
    )
    decision = evaluate_evidence_package(
        package, qualification_store=store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["oos"] == "NOT_RUN"


def test_verifier_reference_checks(tmp_path) -> None:
    result = _produce(tmp_path)
    store = QualificationResultStore([tmp_path])
    store.write(result, tmp_path / "qualification_result.json")
    ok, reasons, _ = verify_qualification_result_reference(
        result.result_id,
        store=store,
        expected_research_unit="unit-qr",
        expected_hypothesis="H-QR",
    )
    # VS-02M: the reference verifier requires QUALIFIED, which the wiring policy makes
    # unreachable while `replication` is not wireable (R2 BLOCKED).
    assert ok is False
    assert reasons == ("QUALIFICATION_STATUS:NOT_QUALIFIED",)
