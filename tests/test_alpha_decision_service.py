"""Phase AL-3.4: AlphaDecisionService runtime wiring + audit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from sigforge.application.factory import build_app
from sigforge.contracts.alpha_decision import AlphaDecision, AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.decision_service import (
    AlphaDecisionService,
    attach_alpha_decision_service,
)
from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.strategy_selection import (
    StrategySelection,
)
from sigforge.persistence.decision_ledger import DecisionLedger


def _build_args() -> dict:
    return dict(
        alpha_scores=AlphaScoreSet(
            scores={
                "momentum": AlphaScore(
                    kind="shadow_alpha",
                    samples=20,
                    ic=0.1,
                    stability=0.8,
                    score=0.5,
                )
            }
        ),
        strategy_selection=StrategySelection(
            selected=["momentum"],
            weights={"momentum": 1.0},
        ),
        allocation={"momentum": 0.6},
        strategy_id="momentum",
        symbol="BTC/USDT",
        direction="long",
        regime_context="trending",
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )


def _service(tmp_path) -> tuple[AlphaDecisionService, DecisionLedger]:
    ledger = DecisionLedger(tmp_path / "audit.db")
    fixed_now = datetime(2026, 8, 8, 0, 10, tzinfo=timezone.utc)
    return AlphaDecisionService(
        ledger=ledger,
        now_fn=lambda: fixed_now,
    ), ledger


def test_full_lifecycle_with_audit(tmp_path) -> None:
    service, ledger = _service(tmp_path)
    decision = service.build_decision(**_build_args())
    assert decision.status == AlphaDecisionStatus.VALIDATED
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_CREATED")
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_VALIDATED")

    service.submit_for_approval(decision.decision_id)
    approved = service.approve(decision.decision_id)
    assert approved.status == AlphaDecisionStatus.APPROVED
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_APPROVED")

    intent = service.to_intent(decision.decision_id, equity_usdt=1000.0)
    assert intent.symbol == "BTC/USDT"
    assert intent.strategy_source["decision_id"] == decision.decision_id
    assert ledger.has_stage(decision.decision_id, "ALPHA_INTENT_BUILT")


def test_unapproved_decision_cannot_build_intent(tmp_path) -> None:
    service, _ = _service(tmp_path)
    decision = service.build_decision(**_build_args())
    service.submit_for_approval(decision.decision_id)
    with pytest.raises(ValueError):
        service.to_intent(decision.decision_id)


def test_audit_is_idempotent(tmp_path) -> None:
    service, ledger = _service(tmp_path)
    decision = AlphaDecision(
        decision_id="manual-d1",
        strategy_id="momentum",
        symbol="BTC/USDT",
        confidence=0.6,
    )
    first = service.record_audit(decision, stage="ALPHA_DECISION_CREATED")
    second = service.record_audit(decision, stage="ALPHA_DECISION_CREATED")
    assert first is not None
    assert second is None
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_CREATED")


def test_rejected_decision_only_writes_created(tmp_path) -> None:
    service, ledger = _service(tmp_path)
    args = _build_args()
    args["alpha_scores"] = AlphaScoreSet(
        scores={
            "momentum": AlphaScore(
                kind="shadow_alpha",
                samples=3,  # below min_samples -> rejected
                score=0.5,
            )
        }
    )
    decision = service.build_decision(**args)
    assert decision.status == AlphaDecisionStatus.REJECTED
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_CREATED")
    assert not ledger.has_stage(decision.decision_id, "ALPHA_DECISION_VALIDATED")


def test_repeated_analyze_does_not_duplicate_events(tmp_path) -> None:
    service, ledger = _service(tmp_path)
    decision = service.build_decision(**_build_args())
    # Simulate a second analyze pass producing the same deterministic decision.
    duplicate = decision.model_copy(deep=True)
    service._decisions[duplicate.decision_id] = duplicate
    service.record_audit(duplicate, stage="ALPHA_DECISION_CREATED")
    service.record_audit(duplicate, stage="ALPHA_DECISION_VALIDATED")
    events = [
        r
        for r in ledger.get_chain(decision.decision_id)
        if r["stage"] in {
            "ALPHA_DECISION_CREATED",
            "ALPHA_DECISION_VALIDATED",
        }
    ]
    assert sum(1 for e in events if e["stage"] == "ALPHA_DECISION_CREATED") == 1
    assert sum(1 for e in events if e["stage"] == "ALPHA_DECISION_VALIDATED") == 1


def test_attach_is_idempotent() -> None:
    app = SimpleNamespace(alpha_decision_service=None, decision_ledger=None)
    first = attach_alpha_decision_service(app)
    second = attach_alpha_decision_service(app)
    assert first is second


def test_build_app_exposes_service(tmp_path) -> None:
    sf = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    assert sf.alpha_decision_service is not None
    assert sf.alpha_decision_service._ledger is sf.decision_ledger
