from __future__ import annotations

import pytest

from sigforge.contracts.research_evidence import ResearchEvidence
from sigforge.contracts.research_result import ResearchResult


def _result() -> ResearchResult:
    return ResearchResult(
        research_run_id="a" * 64,
        research_unit_ref="RU-1",
        hypothesis_ref="hyp-1",
        dataset_identity_fingerprint="b" * 64,
        validation_trace_ids=("trace-1",),
        validation_contract_ref="claim-policy-v1",
        measurement_status="MEASURED",
        ic_mean=0.1,
        sample_count=10,
        returns_ref="returns-1",
        returns_fingerprint="c" * 64,
        edge_metrics={"net_edge_bps": "22.5"},
        oos_artifact_refs={"oos": "oos.json"},
        window_returns_source="returns.json",
        measurement_source_fingerprint="d" * 64,
        producer_identity="test",
        produced_at_utc="2026-09-22T00:00:00Z",
    )


def test_research_evidence_is_candidate_free_and_content_addressed() -> None:
    result = _result()
    evidence = ResearchEvidence.from_research_result(
        result,
        producer_identity="producer-a",
        produced_at_utc="2026-09-22T01:00:00Z",
    )

    assert evidence.research_result_id == result.research_result_id
    assert evidence.research_result_fingerprint == result.research_result_id
    assert "candidate_id" not in evidence.model_dump(mode="json")
    assert evidence.research_evidence_id == evidence.evidence_fingerprint


def test_research_evidence_rejects_candidate_fields() -> None:
    result = _result()
    evidence = ResearchEvidence.from_research_result(
        result,
        producer_identity="producer",
    )
    raw = evidence.model_dump(mode="json")
    raw["candidate_id"] = "synthetic"
    with pytest.raises(ValueError):
        ResearchEvidence.model_validate(raw)


def test_research_evidence_metadata_does_not_change_identity() -> None:
    result = _result()
    first = ResearchEvidence.from_research_result(
        result,
        producer_identity="producer-a",
        produced_at_utc="2026-09-22T01:00:00Z",
    )
    second = ResearchEvidence.from_research_result(
        result,
        producer_identity="producer-b",
        produced_at_utc="2026-09-23T01:00:00Z",
    )

    assert first.research_evidence_id == second.research_evidence_id


def test_research_evidence_changes_when_research_result_changes() -> None:
    first = ResearchEvidence.from_research_result(
        _result(), producer_identity="producer"
    )
    changed_result = _result().model_copy(update={"validation_contract_ref": "other"})
    second = ResearchEvidence.from_research_result(
        changed_result, producer_identity="producer"
    )

    assert first.research_evidence_id != second.research_evidence_id


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("research_result_id", "e" * 64),
        ("research_result_fingerprint", "e" * 64),
    ],
)
def test_research_evidence_rejects_result_anchor_mismatch(
    field: str, value: str
) -> None:
    result = _result()
    payload = ResearchEvidence.from_research_result(
        result, producer_identity="producer"
    )
    raw = payload.model_dump(mode="json")
    raw[field] = value
    with pytest.raises(ValueError):
        ResearchEvidence.model_validate(raw)
