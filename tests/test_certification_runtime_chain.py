"""K9: real runtime chain - measured ledger evidence to TradeIntent.

Chain under test (all production code paths, no fabricated refs):

    EvaluationLedger(alpha_validation, measured)
      -> load_latest_measured_validation -> validate_alpha_evidence
      -> EvidencePackage (canonical sealed input)
      -> evaluate_evidence_package (unique Certification Authority)
      -> CertificationDecision (append-only)
      -> CertifiedCandidateFactory
      -> CertificationProvenanceVerifier
      -> StrategyIntentResolver -> StrategyEngine -> TradeIntent

This is an engineering-chain test: the numbers are synthetic but they flow
through the real runtime interfaces. It is never market validity.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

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
from sigforge.application.research_certification import (
    evaluate_evidence_package,
)
from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.contracts.intent import IntentType
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.research.governance import dataset_fingerprint

HYPOTHESIS_ID = "H-K9-RUNTIME"
SYMBOL = "SOL/USDT"


def _seed_runtime_evidence(tmp_path) -> str:
    """Write one real measured alpha_validation record (runtime write path)."""
    ledger = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    evidence = ValidationEvidence(
        hypothesis_id=HYPOTHESIS_ID,
        ic_mean=0.08,
        ic_ir=0.4,
        sample_n=60,
        verdict_status="passed",
        judgment="gate passed (synthetic numbers)",
        measurement_source="measured",
        window_returns_source="research:k9-runtime",
        window_returns=[0.005] * 60,  # constant 50 bps forward returns
        horizon="6",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    record_validation_evidence(ledger, evidence)
    return HYPOTHESIS_ID


def test_runtime_measured_evidence_reaches_strategy_intent(tmp_path) -> None:
    _seed_runtime_evidence(tmp_path)

    # -- runtime evidence provider (production path) ------------------------
    app = SimpleNamespace(data_dir=str(tmp_path))
    provider = build_production_evidence_provider(
        app,
        horizon=6,
        symbol_to_hypothesis={SYMBOL: HYPOTHESIS_ID},
    )
    alpha_evidence = provider(SYMBOL)
    assert alpha_evidence is not None, "runtime evidence provider returned None"
    assert alpha_evidence.evidence_gate_passed is True
    assert alpha_evidence.certified is True  # deprecated alias, same gate

    # HG-QR-10: qualification reference must be a verifiable artifact.
    # CONTROLLED FIXTURE ClaimVerdict - labeled, never production evidence.
    from sigforge.application.qualification_result_producer import (
        build_qualification_result,
    )
    from sigforge.application.qualification_result_store import (
        QualificationResultStore,
    )
    from sigforge.layer7_evolution.alpha.claim_verdict import ClaimVerdict

    claim = ClaimVerdict(
        hypothesis_id=HYPOTHESIS_ID,
        status="CLAIMED",
        reason="test fixture",
        evidence_count=60,
        complete_windows=3,
        provenance_fingerprint="e" * 64,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    qual_dir = tmp_path / "qual_artifacts"
    qual_dir.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    for name in ("oos", "robustness", "replication", "multiplicity"):
        f = qual_dir / f"{name}.json"
        content = json.dumps({"criterion": name, "verdict": "PASS"})
        f.write_text(content, encoding="utf-8")
        artifacts[name] = (str(f), hashlib.sha256(content.encode("utf-8")).hexdigest())
    qual_result = build_qualification_result(
        research_unit_ref="unit-k9",
        research_unit_identity_sha256="a" * 64,
        research_unit_lock_sha256="b" * 64,
        hypothesis_ref=HYPOTHESIS_ID,
        evaluation_contract_ref="contract-k9",
        claim_verdict_fingerprint=claim.provenance_fingerprint,
        claim_status=claim.status,
        criterion_artifacts=artifacts,
        producer_identity="k9-producer",
    )
    assert qual_result is not None
    assert qual_result.qualification_status == "QUALIFIED"
    qualification_store = QualificationResultStore([tmp_path])
    qualification_store.write(qual_result, tmp_path / "qualification_result.json")

    # -- canonical sealed package -------------------------------------------
    package = build_evidence_package_from_alpha_evidence(
        evidence=alpha_evidence,
        research_run_id="run-k9",
        candidate_id="cand-k9",
        hypothesis_id=HYPOTHESIS_ID,
        dataset_fingerprint=dataset_fingerprint(
            {"unit": "H-K9-RUNTIME", "rows": 60}
        ),
        horizon=6,
        window_returns_source="research:k9-runtime",
        research_unit_id="unit-k9",
        evaluation_contract_ref="contract-k9",
        qualification_result_ref=qual_result.result_id,
        qualification_criteria_claims={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
    )
    assert package is not None

    # -- unique Certification Authority --------------------------------------
    decision = evaluate_evidence_package(
        package,
        qualification_store=qualification_store,
        evidence_ledger=EvaluationLedger(tmp_path / "sigforge_evaluation.db"),
    )
    assert decision.decision == "CERTIFIED", decision.decision_reason
    assert decision.evidence_fingerprint == package.evidence_fingerprint

    # -- append-only persistence ---------------------------------------------
    store = DecisionStore([tmp_path])
    artifact = store.write(decision, tmp_path / "certification_decision.json")
    assert artifact.exists()

    # -- certified candidate factory ------------------------------------------
    candidate = certified_candidate_from_decision(
        package=package,
        decision=decision,
        evidence=alpha_evidence,
        symbol=SYMBOL,
        direction="long",
        horizon=6,
    )
    assert candidate is not None
    assert candidate.certified is True

    # -- single-trust-root provenance verification ----------------------------
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is True, verdict.reasons

    # GAP-C: the strategy identity must be production-authorized in the
    # durable registry (ephemeral test fixture).
    from tests.certauth_helpers import seed_registry

    registry = seed_registry(
        decision, path=tmp_path / "strategy_registry.json", strategy_version="k9-model"
    )

    # -- strategy authority: resolver -> engine -> intent ---------------------
    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=MarketContext(
            symbol=SYMBOL,
            timestamp=datetime.now(timezone.utc),
            regime="trending",
        ),
        equity_usdt=Decimal("1000"),
        exit_plan=ExitPlan(
            risk_budget_pct=Decimal("0.01"),
            stop_distance_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        evidence=EvidenceMeta(
            evidence_id=decision.evidence_fingerprint,
            model_version="k9-model",
            feature_version="k9-features",
            sample_count=60,
            confidence=Decimal("0.9"),
        ),
        decision_store=store,
        strategy_registry=registry,
    )
    assert intent is not None, "runtime chain produced no intent"
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.strategy_source is not None
    # GAP-B: candidate_id is the certification candidate identity;
    # strategy_id is the strategy/hypothesis identity.
    assert intent.strategy_source["candidate_id"] == "cand-k9"
    assert intent.strategy_source["strategy_id"] == HYPOTHESIS_ID
    assert intent.strategy_source["evidence_id"] == decision.evidence_fingerprint


def test_runtime_chain_fails_closed_without_qualification(tmp_path) -> None:
    """B2: same evidence but no QualificationResult -> NOT_CERTIFIED."""
    _seed_runtime_evidence(tmp_path)
    app = SimpleNamespace(data_dir=str(tmp_path))
    provider = build_production_evidence_provider(
        app, horizon=6, symbol_to_hypothesis={SYMBOL: HYPOTHESIS_ID}
    )
    alpha_evidence = provider(SYMBOL)
    assert alpha_evidence is not None
    package = build_evidence_package_from_alpha_evidence(
        evidence=alpha_evidence,
        research_run_id="run-k9-nq",
        candidate_id="cand-k9-nq",
        hypothesis_id=HYPOTHESIS_ID,
        dataset_fingerprint=dataset_fingerprint({"unit": "H-K9-RUNTIME", "rows": 60}),
        horizon=6,
        window_returns_source="research:k9-runtime",
        qualification_result_ref="",  # MISSING on purpose
        qualification_criteria_claims={
            "oos": "PASS",  # producer tries to self-declare
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
    )
    assert package is not None
    decision = evaluate_evidence_package(package)
    assert decision.decision == "NOT_CERTIFIED"
    for name in ("oos", "robustness", "replication", "multiplicity"):
        assert decision.criteria_results[name] == "NOT_RUN"
