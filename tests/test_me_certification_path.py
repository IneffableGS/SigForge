"""M-E — Qualification -> Candidate -> Package -> Certification orchestration.

Fixture chains are SYNTHETIC test-only mechanics proofs. Real-path behavior
(INSUFFICIENT -> NO_CANDIDATE, no package, no certification) uses static bars.
No orders, no threshold changes, no production contact.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sigforge.application.canonical_certification_path import (
    CertificationPathError,
    candidate_to_package,
    package_to_certification,
    qualify_to_candidate,
)
from sigforge.application.qualification_result_store import (
    QualificationResultStore,
)
from sigforge.application.candidate_registry import (
    CandidateLifecycleStore,
    CandidateRegistry,
)
from sigforge.application.claim_plane_adapter import run_claim
from sigforge.application.research_foundation_run import (
    FoundationRunConfig,
    run_foundation,
)
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from tests.conftest import requires_local_data


def _synthetic_bars(n: int = 120, *, seed: float = 30000.0) -> list[dict]:
    bars = []
    price = seed
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _req_file(directory: Path) -> Path:
    import json as _json
    Path(directory).mkdir(parents=True, exist_ok=True)
    path = Path(directory) / "req.jsonl"
    record = {
        "kind": "registry_research_requirement", "hypothesis_id": "H03",
        "declared_by": "me-test", "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    path.write_text(_json.dumps(record, sort_keys=True) + chr(10), encoding="utf-8")
    return path


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-me-test",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": "BTC/USDT"},
        feature_dependency_identity="features-me-test",
        model_dependency_identity="model-me-test",
        source_hypothesis_ref="H03",
    )


def _real_insufficient_chain(tmp_path: Path) -> dict:
    import json as _json
    bars = _synthetic_bars()
    out = asyncio.run(run_foundation(
        FoundationRunConfig(bars=120, ma_fast=5, ma_slow=10,
                            run_root=tmp_path / "run",
                            producer_identity="me-test-v1"),
        bars=bars, source=StaticOHLCVSource(bars=bars),
        requirements_path=_req_file(tmp_path)))
    root = tmp_path / "run"
    manifest = _json.loads((root / "run_manifest.json").read_text())
    record = _json.loads((root / "evidence" / "alpha_evidence.json").read_text())["record"]
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=bars, falsifiable_ic_range=(-0.015, 0.015))
    from sigforge.application.claim_plane_adapter import claim_to_qualification
    identity = out["evidence"]["identity"]
    qualification = claim_to_qualification(
        run_root=root, manifest=manifest, verdict=claimed["verdict"],
        evidence_identity_fp=identity.evidence_identity_fingerprint,
        lock_sha=out["run"]["lock_sha"], producer_identity="me-test-v1")
    return {"out": out, "root": root, "manifest": manifest,
            "qualification": qualification, "identity": identity}


# M-E-1 — INSUFFICIENT -> NO_CANDIDATE (no fabrication)

@requires_local_data("data/universe/binance_spot_v1.json")
def test_insufficient_yields_no_candidate(tmp_path) -> None:
    chain = _real_insufficient_chain(tmp_path)
    registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    lifecycle = CandidateLifecycleStore(tmp_path / "lifecycle.jsonl")
    qstore = QualificationResultStore.from_root(tmp_path / "qstore")
    candidate, record = qualify_to_candidate(
        qualification=chain["qualification"],
        evidence_identity=chain["identity"],
        strategy_definition=_definition(),
        candidate_registry=registry, lifecycle_store=lifecycle,
        qualification_store=qstore,
        run_root=chain["root"])
    assert candidate is None
    assert record.status == "NO_CANDIDATE"
    assert not (chain["root"] / "candidate.json").exists()


# M-E-2 — no candidate -> no package -> certification NOT_RUN

@requires_local_data("data/universe/binance_spot_v1.json")
def test_no_candidate_no_package_no_certification(tmp_path) -> None:
    chain = _real_insufficient_chain(tmp_path)
    package, precord = candidate_to_package(
        candidate=None, evidence=chain["out"]["evidence"]["evidence"],
        run=chain["out"]["run"]["run"], qualification=chain["qualification"],
        run_root=chain["root"])
    assert package is None
    assert precord.status == "NOT_BUILT"
    decision, drecord = package_to_certification(package=None, run_root=chain["root"])
    assert decision is None
    assert drecord.status == "NOT_RUN"


# M-E-3 — missing qualification fails closed (not defaulted)

def test_missing_qualification_rejected(tmp_path) -> None:
    registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    lifecycle = CandidateLifecycleStore(tmp_path / "lifecycle.jsonl")
    with pytest.raises(CertificationPathError):
        qualify_to_candidate(
            qualification=None, evidence_identity=None,
            strategy_definition=_definition(),
            candidate_registry=registry, lifecycle_store=lifecycle,
            run_root=tmp_path)


# M-E-4 — QUALIFIED fixture mechanics (synthetic tmp chain proves wiring)

@requires_local_data("data/universe/binance_spot_v1.json")
def test_qualified_fixture_cannot_form_candidate_under_wiring_policy(tmp_path) -> None:
    """VS-02M: the criterion wiring policy makes QUALIFIED unreachable while `replication`
    is not wireable (R2 BLOCKED), so this fixture can no longer form a Candidate."""
    import json as _json
    from sigforge.application.qualification_result_producer import (
        build_qualification_result,
    )
    from sigforge.contracts.evidence_identity import EvidenceIdentityV1

    chain = _real_insufficient_chain(tmp_path)
    base = chain["qualification"]
    fixture_identity = EvidenceIdentityV1(
        research_run_id="a" * 64, run_fingerprint="b" * 64,
        sequence_id="c" * 64, sequence_fingerprint="c" * 64,
        research_unit_ref=base.research_unit_ref,
        lock_sha256=base.research_unit_lock_sha256,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="H03",
        economic_unit_version="econ-fixture",
        evidence_type="RESEARCH_OOS_EDGE", horizon=6, sample_n=60,
    )
    fixture_fp = fixture_identity.evidence_identity_fingerprint
    qualified = build_qualification_result(
        research_unit_ref=base.research_unit_ref,
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256=base.research_unit_lock_sha256,
        hypothesis_ref=base.hypothesis_ref,
        evaluation_contract_ref=base.evaluation_contract_ref,
        claim_verdict_fingerprint=base.claim_verdict_fingerprint,
        claim_status="CLAIMED",
        criterion_artifacts={k: (v.ref, v.sha256)
                             for k, v in base.criterion_artifacts.items()},
        evidence_refs={"measured": fixture_fp},
        producer_identity="me-fixture-test",
    )
    assert qualified is not None and qualified.qualification_status == "NOT_QUALIFIED"
    registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    lifecycle = CandidateLifecycleStore(tmp_path / "lifecycle.jsonl")
    qstore = QualificationResultStore.from_root(tmp_path / "qstore")
    qstore.write(qualified, tmp_path / "qstore" / "qualification_result.json")
    candidate, record = qualify_to_candidate(
        qualification=qualified, evidence_identity=fixture_identity,
        strategy_definition=_definition(),
        candidate_registry=registry, lifecycle_store=lifecycle,
        qualification_store=qstore,
        run_root=tmp_path)
    assert record.status == "NO_CANDIDATE"
    assert candidate is None
    assert not (tmp_path / "candidate.json").exists()
