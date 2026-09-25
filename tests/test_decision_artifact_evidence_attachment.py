"""P3 attachment-compatibility tests (RCS-15B / Human Decision D-JEV-09-P3).

    TEST FIXTURE != REAL RESEARCH EVIDENCE

Everything below is a contract-level compatibility fixture built in memory or in
``tmp_path``: the ResearchEvidence and the lock artifact used here are FIXTURES, not
materialized research provenance.  No fixture is written into docs/, data/ or any
governed evidence directory, and no ResearchResult / ResearchEvidence / LOCK /
QualificationResult / Candidate is created as a repository artifact by this phase.

Offline only: no Jev API, no network, no new observation, no research run.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.research_evidence_builder import (
    EvidenceAttachmentError,
    attach_decision_artifact,
)
from sigforge.contracts.decision_artifact_v1 import DecisionArtifactV1
from sigforge.contracts.research_evidence import ResearchEvidence
from sigforge.layer2_forecast import decision_artifact_builder as builder

REPO = Path(__file__).resolve().parents[1]
OBS_PATH = REPO / "docs/research/rcs-15b/recovery-immutable-evidence/A.json"
FIXTURE = REPO / "docs/research/rcs-15/validation-fixture.json"

#: a REAL lock artifact in this tree that the canonical resolver cannot resolve
#: (the repo's lock artifacts drift from the resolver's expected schema).
UNRESOLVABLE_REAL_LOCK = REPO / "docs/research/rg-05/research_unit_lock.json"


# --------------------------------------------------------------------- fixtures


def _fingerprint(payload: dict) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _fixture_lock(tmp_path: Path, *, unit_id: str = "RU-P3-FIXTURE") -> Path:
    """TEST FIXTURE lock (tmp_path only) — resolvable by the canonical resolver."""
    identity_payload = {
        "hypothesis_family_id": "HYP-P3",
        "factor_family_ids": ["FACTOR-1"],
        "strategy_logic_fingerprint": "1" * 64,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
    }
    lock = {
        "lock_type": "ru-lock-v1",
        "research_unit_id": unit_id,
        "identity_state": "FROZEN",
        "classification_state": "FINAL",
        "lock_state": "LOCKED",
        "locked_at_utc": "2026-09-25T00:00:00Z",
        "hypothesis_family_id": "HYP-P3",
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
        "identity_sha256": _fingerprint(identity_payload),
        "identity_payload_basis": {"base_fields": list(identity_payload)},
    }
    lock["lock_sha256"] = _fingerprint(
        {key: value for key, value in lock.items() if key != "lock_sha256"}
    )
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _fixture_evidence(*, unit_id: str = "RU-P3-FIXTURE", **overrides) -> ResearchEvidence:
    """TEST FIXTURE ResearchEvidence — NOT real, NOT persisted, NOT a ResearchResult."""
    fields = {
        "research_result_id": "a" * 64,
        "research_result_fingerprint": "a" * 64,
        "research_run_id": "1" * 64,
        "research_unit_ref": unit_id,
        "hypothesis_ref": "HYP-P3",
        "dataset_identity_fingerprint": "2" * 64,
        "validation_trace_ids": ("trace-p3-fixture",),
        "validation_contract_ref": "eval-v1",
        "measurement_status": "MEASURED",
        "producer_identity": "p3-fixture-producer (TEST FIXTURE)",
    }
    fields.update(overrides)
    return ResearchEvidence(**fields)


def _artifact() -> DecisionArtifactV1:
    """REAL P2-built DecisionArtifact (from the stored RCS-15B observation)."""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = fixture["validation_state"]
    return builder.build_decision_artifact(
        builder.load_observation(OBS_PATH),
        forecast_fingerprint=state["forecast_fingerprint"],
        state_fingerprint=fixture["state_fingerprint"],
        question_schema_fingerprint=fixture["question_schema_fingerprint"],
        question_schema_version=fixture["question_schema_version"],
        as_of=state["as_of"],
        data_availability_timestamp=state["data_availability_timestamp"],
    )


def _attach(evidence, artifact, lock_path, **overrides):
    params = {
        "declared_decision_fingerprint": getattr(
            artifact, "decision_fingerprint", ""
        )
    }
    params.update(overrides)
    return attach_decision_artifact(
        evidence, artifact, research_unit_lock_path=lock_path, **params
    )


# ------------------------------------------------------------------- happy path


def test_attachment_reference_only(tmp_path: Path):
    evidence = _fixture_evidence()
    artifact = _artifact()
    attached = _attach(evidence, artifact, _fixture_lock(tmp_path))

    assert isinstance(attached, ResearchEvidence)
    assert (
        attached.evidence_fingerprints["jev_decision_artifact"]
        == artifact.decision_fingerprint
    )
    assert (
        attached.oos_artifact_refs["jev_decision_artifact_ref"]
        == artifact.response_ref
    )
    assert evidence.evidence_fingerprints == {}
    assert evidence.oos_artifact_refs == {}


def test_attachment_is_identity_bearing(tmp_path: Path):
    evidence = _fixture_evidence()
    artifact = _artifact()
    attached = _attach(evidence, artifact, _fixture_lock(tmp_path))
    assert attached.research_evidence_id != evidence.research_evidence_id
    assert attached.research_evidence_id == _attach(
        evidence, artifact, _fixture_lock(tmp_path)
    ).research_evidence_id


def test_attached_identity_is_the_decision_fingerprint(tmp_path: Path):
    artifact = _artifact()
    attached = _attach(_fixture_evidence(), artifact, _fixture_lock(tmp_path))
    reference = attached.evidence_fingerprints["jev_decision_artifact"]
    assert reference == artifact.decision_fingerprint
    assert reference != artifact.response_fingerprint
    assert reference != artifact.request_fingerprint
    assert reference != artifact.state_fingerprint


def test_provenance_chain_is_traceable_from_the_attached_reference(tmp_path: Path):
    artifact = _artifact()
    attached = _attach(_fixture_evidence(), artifact, _fixture_lock(tmp_path))
    ref = attached.oos_artifact_refs["jev_decision_artifact_ref"]
    assert ref == artifact.response_ref
    assert ref.endswith(
        f"{artifact.request_fingerprint}/{artifact.response_fingerprint}.json"
    )
    assert attached.evidence_fingerprints["jev_decision_artifact"] == (
        artifact.decision_fingerprint
    )


# -------------------------------------------------------------- fail-closed paths


def test_missing_artifact_fail_closed(tmp_path: Path):
    with pytest.raises(EvidenceAttachmentError, match="NOT_A_DECISION_ARTIFACT"):
        _attach(_fixture_evidence(), None, _fixture_lock(tmp_path))
    with pytest.raises(EvidenceAttachmentError, match="NOT_A_DECISION_ARTIFACT"):
        _attach(
            _fixture_evidence(),
            {"decision_fingerprint": "a" * 64},
            _fixture_lock(tmp_path),
        )


def test_missing_declared_decision_fingerprint_fail_closed(tmp_path: Path):
    artifact = _artifact()
    with pytest.raises(
        EvidenceAttachmentError, match="DECISION_ARTIFACT_FINGERPRINT_REQUIRED"
    ):
        _attach(
            _fixture_evidence(),
            artifact,
            _fixture_lock(tmp_path),
            declared_decision_fingerprint="",
        )


def test_declared_fingerprint_mismatch_fail_closed(tmp_path: Path):
    with pytest.raises(
        EvidenceAttachmentError, match="DECISION_ARTIFACT_FINGERPRINT_MISMATCH"
    ):
        _attach(
            _fixture_evidence(),
            _artifact(),
            _fixture_lock(tmp_path),
            declared_decision_fingerprint="b" * 64,
        )


@pytest.mark.parametrize("role", ["response_fingerprint", "request_fingerprint"])
def test_fingerprint_role_confusion_fail_closed(tmp_path: Path, role):
    artifact = _artifact()
    with pytest.raises(EvidenceAttachmentError, match="FINGERPRINT_ROLE_CONFUSION"):
        _attach(
            _fixture_evidence(),
            artifact,
            _fixture_lock(tmp_path),
            declared_decision_fingerprint=getattr(artifact, role),
        )


def test_tampered_artifact_fail_closed(tmp_path: Path):
    artifact = _artifact()
    tampered = artifact.model_copy(update={"decision_fingerprint": "c" * 64})
    with pytest.raises(
        EvidenceAttachmentError, match="DECISION_ARTIFACT_FINGERPRINT_MISMATCH"
    ):
        _attach(_fixture_evidence(), tampered, _fixture_lock(tmp_path))


def test_response_ref_mismatch_fail_closed(tmp_path: Path):
    artifact = _artifact()
    tampered = artifact.model_copy(
        update={
            "response_ref": "docs/research/rcs-15b/recovery-immutable-evidence/A.json"
        }
    )
    with pytest.raises(EvidenceAttachmentError, match="DECISION_ARTIFACT_REF_MISMATCH"):
        _attach(_fixture_evidence(), tampered, _fixture_lock(tmp_path))


def test_unresolvable_real_lock_fail_closed():
    """A real in-tree lock artifact that the canonical resolver cannot resolve."""
    if not UNRESOLVABLE_REAL_LOCK.exists():
        pytest.skip("lock artifact not present")
    with pytest.raises(EvidenceAttachmentError, match="RESEARCH_UNIT_NOT_LOCKED"):
        _attach(_fixture_evidence(), _artifact(), UNRESOLVABLE_REAL_LOCK)


def test_synthetic_unit_binding_fail_closed(tmp_path: Path):
    lock_path = _fixture_lock(tmp_path)
    evidence = _fixture_evidence(unit_id="RU-NOT-THE-LOCKED-UNIT")
    with pytest.raises(EvidenceAttachmentError, match="EVIDENCE_UNIT_BINDING_MISMATCH"):
        _attach(evidence, _artifact(), lock_path)


def test_evidence_anchor_mismatch_fail_closed(tmp_path: Path):
    evidence = _fixture_evidence()
    broken = evidence.model_copy(update={"research_result_id": "d" * 64})
    with pytest.raises(EvidenceAttachmentError, match="EVIDENCE_RESULT_ANCHOR_MISMATCH"):
        _attach(broken, _artifact(), _fixture_lock(tmp_path))


def test_conflicting_existing_attachment_fail_closed(tmp_path: Path):
    evidence = _fixture_evidence(
        evidence_fingerprints={"jev_decision_artifact": "e" * 64}
    )
    with pytest.raises(EvidenceAttachmentError, match="EVIDENCE_FINGERPRINT_CONFLICT"):
        _attach(evidence, _artifact(), _fixture_lock(tmp_path))


def test_legacy_a_style_fingerprint_cannot_form_a_decision_artifact():
    """A definition-A value can never appear in a valid DecisionArtifact (P1 rejects it)."""
    from pydantic import ValidationError

    artifact = _artifact()
    with pytest.raises(ValidationError, match="DECISION_FINGERPRINT_MISMATCH"):
        DecisionArtifactV1(
            **{
                **artifact.model_dump(),
                "decision_fingerprint": (
                    "baf573d71211635e7e344aa4472eff84f639908e4abba1f9914918e4f440afea"
                ),
            }
        )


# ------------------------------------------------- qualification / candidate guard


def test_qualification_and_candidate_objects_are_rejected(tmp_path: Path):
    class _QualificationLike:
        qualification_status = "QUALIFIED"
        decision_fingerprint = "f" * 64

    class _CandidateLike:
        candidate_ref = "CAND-1"

    for wrong in (_QualificationLike(), _CandidateLike(), "decision_fingerprint", 42):
        with pytest.raises(EvidenceAttachmentError, match="NOT_A_DECISION_ARTIFACT"):
            _attach(_fixture_evidence(), wrong, _fixture_lock(tmp_path))


def test_seam_produces_no_qualification_or_candidate(tmp_path: Path):
    attached = _attach(_fixture_evidence(), _artifact(), _fixture_lock(tmp_path))
    assert type(attached) is ResearchEvidence
    assert not hasattr(attached, "qualification_status")
    assert not hasattr(attached, "candidate_ref")

    from sigforge.application import research_evidence_builder as module

    source = Path(module.__file__).read_text(encoding="utf-8")
    for forbidden in (
        "import qualification_result_producer",
        "build_qualification_result",
        "create_candidate",
        "form_candidate",
        "certification_decision",
        "production_execution_authority",
    ):
        assert forbidden not in source
    assert not [n for n in dir(module) if "candidate" in n.lower()]
