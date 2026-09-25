"""Economic measurement -> ResearchResult -> Evidence -> DecisionArtifact chain.

    TEST FIXTURE CHAIN — NOT PRODUCTION EVIDENCE

The ResearchRun / CanonicalSequence / ResearchUnit here are contract test fixtures built
from HG-13 primitives (in memory / tmp_path).  The ONLY real inputs are the P2-built
DecisionArtifact and the canonical producers under test.  Nothing is written into docs/,
data/ or any governed store, and no Candidate / Certification / Authority is created.

The real BM-EDGE-FUTURES-ROUNDTRIP-1 execution stays blocked by D-RC-01.
"""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.application.research_evidence_builder import (
    attach_decision_artifact,
    build_research_evidence,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.layer2_forecast import decision_artifact_builder as dab
from tests.test_economic_producer_gate import _world_and_run
from tests.test_hg01_evidence_boundary import H1, UNIT, _mapping
from tests.test_research_result_economic_adapter import (
    CONTRACT_REF,
    TRACES,
    _produce,
)
from tests.test_research_unit_resolver_compatibility import _write_lock

REPO = Path(__file__).resolve().parents[1]
OBS = REPO / "docs/research/rcs-15b/recovery-immutable-evidence/A.json"
FIXTURE = REPO / "docs/research/rcs-15/validation-fixture.json"
DECISION_FINGERPRINT = (
    "ea81378545be12324244816efabe0b83192282f8bb9f4c258231c465bf55cfed"
)


def _real_decision_artifact():
    """The P2-built real artifact (identity never reconstructed here)."""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = fixture["validation_state"]
    return dab.build_decision_artifact(
        dab.load_observation(OBS),
        forecast_fingerprint=state["forecast_fingerprint"],
        state_fingerprint=fixture["state_fingerprint"],
        question_schema_fingerprint=fixture["question_schema_fingerprint"],
        question_schema_version=fixture["question_schema_version"],
        as_of=state["as_of"],
        data_availability_timestamp=state["data_availability_timestamp"],
    )


def _chain(tmp_path: Path):
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)
    store = ResearchResultStore.from_root(tmp_path / "results")
    store.save(result)
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=store,
        producer_identity="fixture-producer",
    )
    artifact = _real_decision_artifact()
    attached = attach_decision_artifact(
        evidence,
        artifact,
        declared_decision_fingerprint=artifact.decision_fingerprint,
        research_unit_lock_path=_write_lock(tmp_path, research_unit_id=UNIT),
    )
    return result, evidence, artifact, attached


def test_chain_materializes_every_stage_with_exact_anchors(tmp_path: Path):
    result, evidence, artifact, attached = _chain(tmp_path)

    assert result.measurement_status == "MEASURED" and result.sample_count == 1
    assert evidence.research_result_id == result.research_result_id
    assert evidence.research_result_fingerprint == result.research_result_id
    assert evidence.validation_trace_ids == TRACES
    assert evidence.research_unit_ref == UNIT
    assert evidence.dataset_identity_fingerprint == result.dataset_identity_fingerprint
    assert artifact.decision_fingerprint == DECISION_FINGERPRINT
    assert attached.evidence_fingerprints["jev_decision_artifact"] == DECISION_FINGERPRINT
    assert attached.research_evidence_id != evidence.research_evidence_id  # attachment is identity-bearing
    assert type(attached).__name__ == "ResearchEvidence"


def test_gate_b_invariants_hold(tmp_path: Path):
    result, evidence, artifact, attached = _chain(tmp_path)

    # no identity substitution between the stages
    assert evidence.research_result_id == result.research_result_id
    assert evidence.research_run_id == result.research_run_id
    assert attached.evidence_fingerprints["jev_decision_artifact"] == (
        artifact.decision_fingerprint
    )
    assert attached.oos_artifact_refs["jev_decision_artifact_ref"] == (
        artifact.response_ref
    )
    # the measurement itself is untouched (no mutation, no re-derivation)
    assert result.edge_metrics["net_bps"] is not None
    assert result.injected_measurement is False
    # no Jev authority leakage: the attachment is a reference only
    assert not hasattr(attached, "qualification_status")
    assert not hasattr(attached, "candidate_ref")


def test_qualification_producer_returns_its_real_output(tmp_path: Path):
    _result, _evidence, _artifact, attached = _chain(tmp_path)
    qualification = build_qualification_result(
        research_unit_ref=UNIT,
        research_unit_identity_sha256=H1,
        research_unit_lock_sha256=H1,
        hypothesis_ref=_mapping().research_hypothesis_ref,
        evaluation_contract_ref=CONTRACT_REF,
        claim_verdict_fingerprint="f" * 64,
        claim_status="CLAIMED",
        criterion_artifacts={},
        evidence_refs={"research_evidence": attached.research_evidence_id},
        producer_identity="fixture-producer",
    )
    assert qualification is not None
    # the producer's own rule: QUALIFIED needs CLAIMED + all four criteria PASS + unit lock.
    assert set(qualification.criterion_results) == {
        "oos",
        "robustness",
        "replication",
        "multiplicity",
    }
    assert set(qualification.criterion_results.values()) == {"NOT_RUN"}
    assert qualification.qualification_status in {"INSUFFICIENT", "NOT_QUALIFIED"}
    assert qualification.qualification_status != "QUALIFIED"
