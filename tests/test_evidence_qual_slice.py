"""Focused slice: ResearchResult -> ResearchEvidence -> Qualification delegation.

Static fixtures only. Proves the Evidence->Qualification seam delegates to the
existing producer, carries the research_evidence binding, and fail-closes on
evidence mismatch / unresolvable evidence.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.research_evidence_builder import (
    ResearchEvidenceBuildError,
    build_research_evidence,
)
from sigforge.application.research_evidence_qualification import (
    ResearchEvidenceQualificationError,
    build_qualification_from_research_evidence,
    verify_research_evidence_for_qualification,
)
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.research_evidence import ResearchEvidence
from sigforge.contracts.research_result import ResearchResult

TS = "2026-09-27T00:00:00.000000Z"


def _result() -> ResearchResult:
    return ResearchResult(
        research_run_id="b" * 64,
        research_unit_ref="RU-1",
        hypothesis_ref="hyp-1",
        dataset_identity_fingerprint="c" * 64,
        validation_trace_ids=("trace-1",),
        validation_contract_ref="claim-v1",
        measurement_status="MEASURED",
        producer_identity="producer",
        produced_at_utc=TS,
    )


def _save_result(tmp_path: Path) -> tuple[ResearchResultStore, str]:
    store = ResearchResultStore.from_root(tmp_path / "results")
    result = _result()
    store.save(result)
    return store, result.research_result_id


def test_result_to_evidence_to_qualification_delegates(tmp_path: Path) -> None:
    result_store, result_id = _save_result(tmp_path)
    evidence = build_research_evidence(
        result_id,
        result_store=result_store,
        producer_identity="evidence-producer",
        produced_at_utc=TS,
    )
    assert evidence.research_result_id == result_id
    assert evidence.research_unit_ref == "RU-1"
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    store.save(evidence)
    verified = verify_research_evidence_for_qualification(
        evidence.research_evidence_id,
        evidence_store=store,
        expected_research_run_id=evidence.research_run_id,
        expected_research_unit_ref="RU-1",
    )
    result = build_qualification_from_research_evidence(
        verified,
        qualification_kwargs={
            "research_unit_ref": "RU-1",
            "research_unit_identity_sha256": "d" * 64,
            "research_unit_lock_sha256": "",
            "hypothesis_ref": "hyp-1",
            "evaluation_contract_ref": "eval-v1",
            "claim_verdict_fingerprint": "e" * 64,
            "claim_status": "CLAIMED",
            "producer_identity": "qualifier",
            "produced_at_utc": TS,
        },
    )
    assert result is not None
    assert result.evidence_refs["research_evidence"] == evidence.research_evidence_id
    assert result.evidence_refs["research_result"] == result_id
    assert result.qualification_status == "NOT_QUALIFIED"


def test_unknown_result_fails_closed(tmp_path: Path) -> None:
    store = ResearchResultStore.from_root(tmp_path / "results")
    with pytest.raises(ResearchEvidenceBuildError, match="RESEARCH_RESULT_UNRESOLVED"):
        build_research_evidence(
            "a" * 64,
            result_store=store,
            producer_identity="evidence-producer",
        )


def test_evidence_binding_mismatch_fails_closed(tmp_path: Path) -> None:
    result_store, result_id = _save_result(tmp_path)
    evidence = build_research_evidence(
        result_id,
        result_store=result_store,
        producer_identity="evidence-producer",
    )
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    store.save(evidence)
    with pytest.raises(ResearchEvidenceQualificationError, match="RESEARCH_RUN_MISMATCH"):
        verify_research_evidence_for_qualification(
            evidence.research_evidence_id,
            evidence_store=store,
            expected_research_run_id="f" * 64,
        )


def test_qualification_ref_mismatch_fails_closed(tmp_path: Path) -> None:
    result_store, result_id = _save_result(tmp_path)
    evidence = build_research_evidence(
        result_id,
        result_store=result_store,
        producer_identity="evidence-producer",
    )
    with pytest.raises(ResearchEvidenceQualificationError, match="RESEARCH_EVIDENCE_REF_MISMATCH"):
        build_qualification_from_research_evidence(
            evidence,
            qualification_kwargs={
                "research_unit_ref": "RU-1",
                "research_unit_identity_sha256": "d" * 64,
                "research_unit_lock_sha256": "",
                "hypothesis_ref": "hyp-1",
                "evaluation_contract_ref": "eval-v1",
                "claim_verdict_fingerprint": "e" * 64,
                "claim_status": "CLAIMED",
                "producer_identity": "qualifier",
                "evidence_refs": {"research_evidence": "0" * 64},
            },
        )
