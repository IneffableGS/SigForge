from __future__ import annotations

from pathlib import Path

from sigforge.application.research_evidence_qualification import (
    build_qualification_from_research_evidence,
    verify_research_evidence_for_qualification,
)
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.contracts.research_evidence import ResearchEvidence


def _evidence() -> ResearchEvidence:
    return ResearchEvidence(
        research_result_id="a" * 64,
        research_result_fingerprint="a" * 64,
        research_run_id="b" * 64,
        research_unit_ref="RU-1",
        hypothesis_ref="hyp-1",
        dataset_identity_fingerprint="c" * 64,
        validation_trace_ids=("trace-1",),
        validation_contract_ref="claim-v1",
        measurement_status="MEASURED",
        producer_identity="producer",
    )


def test_qualification_adapter_only_delegates_existing_producer(tmp_path: Path) -> None:
    evidence = _evidence()
    store = ResearchEvidenceStore.from_root(tmp_path)
    store.save(evidence)
    verified = verify_research_evidence_for_qualification(
        evidence.research_evidence_id,
        evidence_store=store,
        expected_research_run_id=evidence.research_run_id,
        expected_dataset_identity_fingerprint=evidence.dataset_identity_fingerprint,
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
        },
    )
    assert result is not None
    assert result.criterion_results == {
        "oos": "NOT_RUN",
        "robustness": "NOT_RUN",
        "replication": "NOT_RUN",
        "multiplicity": "NOT_RUN",
    }
    assert result.qualification_status == "NOT_QUALIFIED"
