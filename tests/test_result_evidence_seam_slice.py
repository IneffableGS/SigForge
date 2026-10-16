"""Focused slice: economic Run/Sequence -> ResearchResult -> ResearchEvidence seam.

Static contract fixtures only (in-memory / tmp_path). No network, no H03 LOCK,
no production evidence. Covers: happy-path projection, admitted-but-unlocked
refusal, sample substitution refusal, non-real provenance refusal, evidence
anchor + mismatch fail-closed, qualification delegation carries binding.
"""
from __future__ import annotations

import pytest

from sigforge.application.research_evidence_builder import build_research_evidence
from sigforge.application.research_evidence_qualification import (
    build_qualification_from_research_evidence,
    verify_research_evidence_for_qualification,
)
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_result_adapter import (
    ResearchResultAdapterError,
    research_result_from_economic_measurement,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.canonical_sequence import build_canonical_sequence
from sigforge.contracts.research_evidence import ResearchEvidence
from sigforge.contracts.research_run import SequenceRef
from tests.test_economic_producer_gate import (
    _with_provenance,
    _world,
    _world_and_run,
)
from tests.test_hg01_evidence_boundary import H1
from tests.test_research_result_economic_adapter import CONTRACT_REF, PRODUCER, _unit

TRACES = ("trace-seam-1",)
TS = "2026-09-27T00:00:00.000000Z"


def _produce(*, run, sequence, **overrides):
    params = {
        "research_run": run,
        "sequence": sequence,
        "unit": _unit(),
        "validation_trace_ids": TRACES,
        "validation_contract_ref": CONTRACT_REF,
        "producer_identity": PRODUCER,
        "produced_at_utc": TS,
    }
    params.update(overrides)
    return research_result_from_economic_measurement(**params)


def _rebind(run, samples, proof):
    sequence = build_canonical_sequence(
        research_run_id=run.research_run_id,
        samples=tuple(samples),
        event_partition_proof=proof,
    )
    rebound = run.model_copy(
        update={
            "sequence_ref": SequenceRef(
                sequence_id=sequence.sequence_id,
                sequence_fingerprint=sequence.sequence_fingerprint,
            )
        }
    )
    return rebound, sequence


def test_happy_path_result_evidence_qualification() -> None:
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp())
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)
    assert result.measurement_status == "MEASURED"
    assert result.sample_count == 1
    result_store = ResearchResultStore.from_root(tmp / "results")
    result_store.save(result)
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=result_store,
        producer_identity="evidence-producer",
        produced_at_utc=TS,
    )
    assert evidence.research_result_id == result.research_result_id
    assert evidence.research_run_id == run.research_run_id
    assert evidence.research_unit_ref == run.research_unit_ref
    evidence_store = ResearchEvidenceStore.from_root(tmp / "evidence")
    evidence_store.save(evidence)
    verified = verify_research_evidence_for_qualification(
        evidence.research_evidence_id,
        evidence_store=evidence_store,
        expected_research_run_id=run.research_run_id,
        expected_research_unit_ref=run.research_unit_ref,
    )
    qual = build_qualification_from_research_evidence(
        verified,
        qualification_kwargs={
            "research_unit_ref": run.research_unit_ref,
            "research_unit_identity_sha256": H1,
            "research_unit_lock_sha256": H1,
            "hypothesis_ref": run.hypothesis_identity.research_hypothesis_ref,
            "evaluation_contract_ref": "eval-v1",
            "claim_verdict_fingerprint": "e" * 64,
            "claim_status": "CLAIMED",
            "producer_identity": "qualifier",
            "produced_at_utc": TS,
        },
    )
    assert qual is not None
    assert qual.evidence_refs["research_evidence"] == evidence.research_evidence_id
    assert qual.evidence_refs["research_result"] == result.research_result_id
    assert qual.qualification_status == "NOT_QUALIFIED"


def test_admitted_but_unlocked_unit_refused() -> None:
    _, run, sequence = _world_and_run(count=1)
    with pytest.raises(ResearchResultAdapterError, match="RESEARCH_UNIT_NOT_LOCKED"):
        _produce(run=run, sequence=sequence, unit=_unit(lifecycle_state="ADMITTED"))


def test_sample_substitution_refused() -> None:
    samples, proof = _world(count=1)
    forged = samples[0].model_copy(update={"research_unit_ref": "OTHER-UNIT"})
    _, run, sequence = _world_and_run(count=1)
    forged_run, forged_sequence = _rebind(run, (forged,), proof)
    with pytest.raises(ResearchResultAdapterError, match="SAMPLE_UNIT_MISMATCH"):
        _produce(run=forged_run, sequence=forged_sequence)


def test_non_real_provenance_refused() -> None:
    samples, proof = _world(count=1)
    paper = _with_provenance(samples[0], "PAPER_SIMULATION")
    _, run, sequence = _world_and_run(count=1)
    paper_run, paper_sequence = _rebind(run, (paper,), proof)
    with pytest.raises(ResearchResultAdapterError, match="SAMPLE_NOT_REAL_EXCHANGE_FILL"):
        _produce(run=paper_run, sequence=paper_sequence)


def test_evidence_anchor_and_mismatch_fail_closed(tmp_path) -> None:
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)
    result_store = ResearchResultStore.from_root(tmp_path / "results")
    result_store.save(result)
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=result_store,
        producer_identity="evidence-producer",
    )
    assert evidence.research_result_id == evidence.research_result_fingerprint
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    store.save(evidence)
    with pytest.raises(Exception, match="RESEARCH_RUN_MISMATCH"):
        verify_research_evidence_for_qualification(
            evidence.research_evidence_id,
            evidence_store=store,
            expected_research_run_id="f" * 64,
        )
    with pytest.raises(Exception):
        ResearchEvidence.model_validate(
            {**evidence.model_dump(mode="json"), "research_result_id": "0" * 64}
        )
