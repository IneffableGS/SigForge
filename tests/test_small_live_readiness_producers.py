"""Research-plane readiness fact producer contract tests."""

from __future__ import annotations

from sigforge.application.readiness.producers import (
    ResearchPlaneReadinessInputs,
    build_small_live_readiness_facts_from_research_plane,
)
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from tests.certauth_helpers import seed_decision, verified_candidate

def _evidence(
    *,
    gross_edge_bps: float = 100.0,
    net_edge_bps: float = 90.0,
    ci_low: float = 50.0,
    sample_count: int = 60,
) -> AlphaEvidence:
    return AlphaEvidence(
        alpha_ref="a1",
        hypothesis_id="h1",
        edge_bps=net_edge_bps,
        gross_edge_bps=gross_edge_bps,
        tca_bps=10.0,
        net_edge_bps=net_edge_bps,
        ci_low=ci_low,
        ci_high=120.0,
        sample_count=sample_count,
        certified=False,
        derivation="test",
        provenance={},
        evidence_fingerprints={},
        validated_at="2026-10-13T00:00:00Z",
    )


def test_missing_inputs_remain_blockers() -> None:
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs()
    )
    assert facts.certified_candidate is None
    assert facts.certification_evidence_verified is None
    assert facts.positive_net_economics_verified is None
    assert facts.edge_buffer_verified is None
    assert facts.sample_count_ok is None
    assert facts.multiplicity_accounted is None


def test_valid_economics_maps_research_plane_facts() -> None:
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(evidence=_evidence())
    )
    assert facts.positive_net_economics_verified is True
    assert facts.edge_buffer_verified is True
    assert facts.sample_count_ok is True


def test_insufficient_economics_fails_closed() -> None:
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(
            evidence=_evidence(
                gross_edge_bps=13.0,
                net_edge_bps=3.0,
                ci_low=-5.0,
                sample_count=10,
            )
        )
    )
    assert facts.positive_net_economics_verified is True
    assert facts.edge_buffer_verified is False  # 3 bps net < 5 bps buffer
    assert facts.sample_count_ok is False


def test_bad_economics_does_not_invent_facts() -> None:
    evidence = _evidence()
    evidence.__dict__["net_edge_bps"] = 1000.0
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(evidence=evidence)
    )
    assert facts.positive_net_economics_verified is None
    assert facts.edge_buffer_verified is None
    assert facts.sample_count_ok is None


def test_multiplicity_requires_qualification_pass() -> None:
    class _Qualification:
        criterion_results = {"multiplicity": "NOT_RUN"}

    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(qualification=_Qualification())
    )
    assert facts.multiplicity_accounted is False




def test_verified_provenance_maps_readiness_facts(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(
            candidate=candidate,
            certification_decision_store=store,
        )
    )
    assert facts.certified_candidate is True
    assert facts.certification_evidence_verified is True


def test_unverifiable_provenance_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision).model_copy(
        update={"certification_decision_fingerprint": "e" * 64}
    )
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(
            candidate=candidate,
            certification_decision_store=store,
        )
    )
    assert facts.certified_candidate is False
    assert facts.certification_evidence_verified is False


def test_verified_dataset_identity_maps_immutable_dataset(tmp_path) -> None:
    from sigforge.application.dataset_manifest import build_dataset_identity

    (tmp_path / "f.txt").write_text("abc", encoding="utf-8")
    identity = build_dataset_identity(
        dataset_ref="test",
        files=["f.txt"],
        lock_sha256="a" * 64,
        root=tmp_path,
    )
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(dataset_identity=identity, dataset_root=tmp_path)
    )
    assert facts.immutable_dataset_verified is True


def test_tampered_dataset_identity_fails_closed(tmp_path) -> None:
    from sigforge.application.dataset_manifest import build_dataset_identity

    (tmp_path / "f.txt").write_text("abc", encoding="utf-8")
    identity = build_dataset_identity(
        dataset_ref="test",
        files=["f.txt"],
        lock_sha256="a" * 64,
        root=tmp_path,
    )
    (tmp_path / "f.txt").write_text("changed", encoding="utf-8")
    facts = build_small_live_readiness_facts_from_research_plane(
        ResearchPlaneReadinessInputs(dataset_identity=identity, dataset_root=tmp_path)
    )
    assert facts.immutable_dataset_verified is False
