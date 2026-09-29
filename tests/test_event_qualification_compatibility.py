"""EVQ-5 tests: event QualificationResult downstream compatibility.

Verifies the chain Event Qualification -> QualificationResult -> form_candidate
without modifying Candidate, Claim, Certification or Production semantics.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from sigforge.application.candidate_formation import (
    CandidateFormationError,
    form_candidate,
)
from sigforge.application.event_qualification_policy import (
    FROZEN_EVENT_QUALIFICATION_POLICY,
)
from sigforge.application.event_qualification_producer import (
    produce_event_qualification,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE


def _series(n: int, mean: float) -> list[float]:
    base = [mean - 4.0, mean - 1.0, mean + 1.0, mean + 4.0]
    return [base[i % 4] for i in range(n)]


def _evidence() -> EvidenceIdentityV1:
    return EvidenceIdentityV1(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-evq5",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-evq5",
        economic_unit_version="econ-evq5",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=9,
        sample_n=120,
    )


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-evq5",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 9, "symbol": "SOLUSDT"},
        feature_dependency_identity="features-evq5",
        model_dependency_identity="model-evq5",
        source_hypothesis_ref="hyp-evq5",
    )


def _chain(
    tmp_path: Path, *, long_mean: float, short_mean: float, short_n: int = 60
) -> tuple[Any, EvidenceIdentityV1, QualificationResultStore]:
    evidence = _evidence()
    result = produce_event_qualification(
        policy=dict(FROZEN_EVENT_QUALIFICATION_POLICY),
        research_unit_ref=evidence.research_unit_ref,
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
        hypothesis_ref="hyp-evq5",
        dataset_ref="dataset-evq5",
        evidence_fingerprint=evidence.evidence_identity_fingerprint,
        cost_notional_usdt=10.0,
        cost_funding_rate=None,
        long_returns_bps=_series(60, long_mean),
        short_returns_bps=_series(short_n, short_mean),
        bootstrap_r=2000,
        produced_at_utc="",
    )
    store = QualificationResultStore.from_root(tmp_path / "qualification")
    store.write(result, tmp_path / "qualification" / "qualification_result.json")
    return result, evidence, store


def test_qualified_accepted_with_not_applicable_claim(tmp_path: Path) -> None:
    result, evidence, store = _chain(tmp_path, long_mean=35.0, short_mean=35.0)
    assert result.qualification_status == "QUALIFIED"
    candidate = form_candidate(
        result,
        evidence_identity=evidence,
        strategy_definition=_definition(),
        qualification_store=store,
    )
    assert candidate.research_unit_ref == "unit-evq5"
    assert candidate.hypothesis_ref == "hyp-evq5"
    assert (
        candidate.evidence_identity_fingerprint
        == evidence.evidence_identity_fingerprint
    )


def test_not_qualified_rejected(tmp_path: Path) -> None:
    result, evidence, store = _chain(tmp_path, long_mean=5.0, short_mean=35.0)
    assert result.qualification_status == "NOT_QUALIFIED"
    with pytest.raises(
        CandidateFormationError, match="QUALIFICATION_RESULT_NOT_QUALIFIED"
    ):
        form_candidate(
            result,
            evidence_identity=evidence,
            strategy_definition=_definition(),
            qualification_store=store,
        )


def test_insufficient_rejected(tmp_path: Path) -> None:
    result, evidence, store = _chain(
        tmp_path, long_mean=35.0, short_mean=35.0, short_n=5
    )
    assert result.qualification_status == "INSUFFICIENT"
    with pytest.raises(
        CandidateFormationError, match="QUALIFICATION_RESULT_NOT_QUALIFIED"
    ):
        form_candidate(
            result,
            evidence_identity=evidence,
            strategy_definition=_definition(),
            qualification_store=store,
        )


def test_not_run_rejected(tmp_path: Path) -> None:
    result, evidence, store = _chain(tmp_path, long_mean=35.0, short_mean=35.0)
    not_run = result.model_copy(update={"qualification_status": "NOT_RUN"})
    wide_store = QualificationResultStore.from_root(tmp_path)
    wide_store.write(not_run, tmp_path / "notrun" / "qualification_result.json")
    with pytest.raises(
        CandidateFormationError, match="QUALIFICATION_RESULT_NOT_QUALIFIED"
    ):
        form_candidate(
            not_run,
            evidence_identity=evidence,
            strategy_definition=_definition(),
            qualification_store=wide_store,
        )


def test_consumer_binding_semantics_unchanged(tmp_path: Path) -> None:
    result, evidence, store = _chain(tmp_path, long_mean=35.0, short_mean=35.0)
    other = _evidence().model_copy(
        update={"production_hypothesis_id": "hyp-other"}
    )
    with pytest.raises(CandidateFormationError, match="EVIDENCE_HYPOTHESIS_MISMATCH"):
        form_candidate(
            result,
            evidence_identity=other,
            strategy_definition=_definition(),
            qualification_store=store,
        )
