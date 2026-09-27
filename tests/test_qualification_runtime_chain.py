"""K9-QR: full canonical runtime chain WITH QualificationResult.

    Research Unit(fixture ClaimVerdict - labeled, never production evidence)
      -> QualificationResult (producer, append-only store)
      -> EvidencePackage (qualification_result_ref = result_id)
      -> evaluate_evidence_package (authority verifies the qualification ref)
      -> CertificationDecision -> CertifiedCandidateFactory
      -> CertificationProvenanceVerifier -> StrategyIntentResolver -> TradeIntent

Negative scenarios A-E prove fail-closed behavior at every qualification
failure mode. Fixture ClaimVerdicts are test objects, never production
evidence.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.certification_provenance import (
    verify_certification_provenance,
)
from sigforge.application.certified_candidate import (
    certified_candidate_from_decision,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.evidence_package_producer import (
    build_evidence_package_from_alpha_evidence,
)
from sigforge.application.production_evidence import (
    build_production_evidence_provider,
)
from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.application.qualification_result_store import (
    QualificationResultStore,
)
from sigforge.application.research_certification import (
    evaluate_evidence_package,
)
from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.contracts.intent import IntentType
from sigforge.layer7_evolution.alpha.claim_verdict import ClaimVerdict
from tests.certauth_helpers import canonical_substrate

HYPOTHESIS_ID = "H-QR-RUNTIME"
SYMBOL = "SOL/USDT"
UNIT = "unit-qr-runtime"
CONTRACT = "contract-qr-runtime"


def _seed_runtime_evidence(tmp_path):
    """One canonical measured substrate: run + sequence + ledger + mapping.

    P0-6 Commit 1: the certification entry enforces the canonical economic
    binding, so the measured alpha_validation row must carry the full HG-13
    identity. A bare runtime validation row cannot back a binding.
    """
    return canonical_substrate(
        tmp_path,
        production_hypothesis_id=HYPOTHESIS_ID,
        sample_count=60,
        horizon=6,
        trace_id="trace-qr-runtime",
        window_returns=[0.005] * 60,
    )


def _seed_claim_verdict(*, status: str = "CLAIMED") -> ClaimVerdict:
    """CONTROLLED FIXTURE - labeled test object, never production evidence."""
    return ClaimVerdict(
        hypothesis_id=HYPOTHESIS_ID,
        status=status,  # type: ignore[arg-type]
        reason="test fixture",
        evidence_count=60,
        complete_windows=3,
        provenance_fingerprint="e" * 64,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


def _seed_qualification_result(
    tmp_path,
    *,
    claim_status: str = "CLAIMED",
    missing: tuple[str, ...] = (),
    store: QualificationResultStore | None = None,
) -> tuple[object, QualificationResultStore]:
    artifacts: dict[str, tuple[str, str]] = {}
    import hashlib

    for name in ("oos", "robustness", "replication", "multiplicity"):
        if name in missing:
            continue
        f = tmp_path / "qual_artifacts" / f"{name}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps({"unit": UNIT, "criterion": name, "verdict": "PASS"})
        f.write_text(content, encoding="utf-8")
        artifacts[name] = (
            str(f),
            hashlib.sha256(content.encode("utf-8")).hexdigest(),
        )
    claim = _seed_claim_verdict(status=claim_status)
    result = build_qualification_result(
        research_unit_ref=UNIT,
        research_unit_identity_sha256="a" * 64,
        research_unit_lock_sha256="b" * 64,
        hypothesis_ref=HYPOTHESIS_ID,
        evaluation_contract_ref=CONTRACT,
        claim_verdict_fingerprint=claim.provenance_fingerprint,
        claim_status=claim.status,
        criterion_artifacts=artifacts,
        evidence_refs={"measured_trace": "trace-qr-runtime"},
        producer_identity="qr-runtime-producer",
    )
    assert result is not None
    active_store = store if store is not None else QualificationResultStore([tmp_path])
    active_store.write(result, tmp_path / "qualification_result.json")
    return result, active_store


def _alpha_evidence(tmp_path):
    provider = build_production_evidence_provider(
        SimpleNamespace(data_dir=str(tmp_path)),
        horizon=6,
        symbol_to_hypothesis={SYMBOL: HYPOTHESIS_ID},
    )
    return provider(SYMBOL)


def _package(substrate, alpha_evidence, *, ref: str = "", research_unit_id: str = UNIT):
    return build_evidence_package_from_alpha_evidence(
        evidence=alpha_evidence,
        research_run_id=substrate.run.research_run_id,
        candidate_id="cand-qr",
        hypothesis_id=HYPOTHESIS_ID,
        dataset_fingerprint=(
            substrate.run.dataset_identity.dataset_identity_fingerprint
        ),
        horizon=6,
        window_returns_source="research:qr-runtime",
        research_unit_id=research_unit_id,
        evaluation_contract_ref=CONTRACT,
        qualification_result_ref=ref,
        qualification_criteria_claims={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
    )


def _market():
    return MarketContext(
        symbol=SYMBOL, timestamp=datetime.now(timezone.utc), regime="trending"
    )


def _plan():
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )


def _evidence_meta(decision):
    return EvidenceMeta(
        evidence_id=decision.evidence_fingerprint,
        model_version="qr-model",
        feature_version="qr-features",
        sample_count=60,
        confidence=Decimal("0.9"),
    )


def test_full_qualified_chain_reaches_trade_intent(tmp_path) -> None:
    substrate = _seed_runtime_evidence(tmp_path)
    result, qr_store = _seed_qualification_result(tmp_path)
    assert result.qualification_status == "QUALIFIED"

    alpha_evidence = _alpha_evidence(tmp_path)
    assert alpha_evidence is not None
    package = _package(substrate, alpha_evidence, ref=result.result_id)
    assert package is not None

    decision = evaluate_evidence_package(
        package,
        qualification_store=qr_store,
        **substrate.canonical_inputs(),
    )
    assert decision.decision == "CERTIFIED", decision.decision_reason

    decision_store = DecisionStore([tmp_path])
    decision_store.write(decision, tmp_path / "certification_decision.json")

    candidate = certified_candidate_from_decision(
        package=package,
        decision=decision,
        evidence=alpha_evidence,
        symbol=SYMBOL,
        direction="long",
        horizon=6,
    )
    assert candidate is not None
    verdict = verify_certification_provenance(candidate, decision_store)
    assert verdict.ok is True, verdict.reasons

    from tests.certauth_helpers import seed_registry

    registry = seed_registry(
        decision, path=tmp_path / "strategy_registry.json", strategy_version="qr-model"
    )

    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=_market(),
        equity_usdt=Decimal("1000"),
        exit_plan=_plan(),
        evidence=_evidence_meta(decision),
        decision_store=decision_store,
        strategy_registry=registry,
    )
    assert intent is not None
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.strategy_source is not None
    assert intent.strategy_source["candidate_id"] == "cand-qr"
    assert intent.strategy_source["strategy_id"] == HYPOTHESIS_ID
    assert (
        intent.strategy_source["evidence_id"] == decision.evidence_fingerprint
    )


def test_scenario_a_missing_qualification_fail_closed(tmp_path) -> None:
    """Scenario A: no QualificationResult -> NOT_RUN -> NOT_CERTIFIED -> no intent."""
    substrate = _seed_runtime_evidence(tmp_path)
    alpha_evidence = _alpha_evidence(tmp_path)
    package = _package(substrate, alpha_evidence, ref="")
    decision = evaluate_evidence_package(
        package,
        qualification_store=QualificationResultStore([tmp_path]),
        **substrate.canonical_inputs(),
    )
    assert decision.decision == "NOT_CERTIFIED"
    for name in ("oos", "robustness", "replication", "multiplicity"):
        assert decision.criteria_results[name] == "NOT_RUN"
    from sigforge.contracts.certification_decision import CertificationDecision
    from tests.certauth_helpers import verified_candidate

    decision_store = DecisionStore([tmp_path])
    fake_candidate = verified_candidate(decision)
    assert verify_certification_provenance(fake_candidate, decision_store).ok is False
    assert (
        certified_candidate_from_decision(
            package=package,
            decision=decision,
            evidence=alpha_evidence,
            symbol=SYMBOL,
        )
        is None
    )
    assert (
        StrategyIntentResolver().resolve(
            candidate=fake_candidate,
            market=_market(),
            equity_usdt=Decimal("1000"),
            exit_plan=_plan(),
            decision_store=decision_store,
        )
        is None
    )


def test_scenario_b_tampered_qualification_fail_closed(tmp_path) -> None:
    substrate = _seed_runtime_evidence(tmp_path)
    result, qr_store = _seed_qualification_result(tmp_path)
    alpha_evidence = _alpha_evidence(tmp_path)
    package = _package(substrate, alpha_evidence, ref=result.result_id)
    # tamper the persisted artifact AFTER binding
    artifact_path = Path(result.criterion_artifacts["oos"].ref)
    artifact_path.write_text("tampered", encoding="utf-8")
    decision = evaluate_evidence_package(
        package, qualification_store=qr_store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["oos"] == "NOT_RUN"


def test_scenario_c_wrong_research_unit_fail_closed(tmp_path) -> None:
    substrate = _seed_runtime_evidence(tmp_path)
    result, qr_store = _seed_qualification_result(tmp_path)
    alpha_evidence = _alpha_evidence(tmp_path)
    package = _package(
        substrate, alpha_evidence, ref=result.result_id, research_unit_id="unit-OTHER"
    )
    decision = evaluate_evidence_package(
        package, qualification_store=qr_store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"


def test_scenario_d_missing_criterion_artifact_fail_closed(tmp_path) -> None:
    substrate = _seed_runtime_evidence(tmp_path)
    result, qr_store = _seed_qualification_result(tmp_path, missing=("replication",))
    assert result.qualification_status != "QUALIFIED"
    alpha_evidence = _alpha_evidence(tmp_path)
    package = _package(substrate, alpha_evidence, ref=result.result_id)
    decision = evaluate_evidence_package(
        package, qualification_store=qr_store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"


def test_scenario_e_fingerprint_mismatch_fail_closed(tmp_path) -> None:
    """Result JSON tampered post-persistence -> original ref unresolvable."""
    substrate = _seed_runtime_evidence(tmp_path)
    result, qr_store = _seed_qualification_result(tmp_path)
    alpha_evidence = _alpha_evidence(tmp_path)
    package = _package(substrate, alpha_evidence, ref=result.result_id)
    target = tmp_path / "qualification_result.json"
    doc = json.loads(target.read_text(encoding="utf-8"))
    doc["result"]["hypothesis_ref"] = "H-TAMPERED"
    target.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    decision = evaluate_evidence_package(
        package, qualification_store=qr_store, **substrate.canonical_inputs()
    )
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["oos"] == "NOT_RUN"
