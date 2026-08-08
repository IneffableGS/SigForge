"""Phase AL-3.4: AlphaDecisionService runtime wiring + audit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from sigforge.application.factory import build_app
from sigforge.contracts.alpha_decision import AlphaDecisionStatus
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
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION")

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
    decision = service.build_decision(**_build_args())
    first = service.record_audit(decision, stage="ALPHA_DECISION_MANUAL")
    second = service.record_audit(decision, stage="ALPHA_DECISION_MANUAL")
    assert first is not None
    assert second is None
    assert ledger.has_stage(decision.decision_id, "ALPHA_DECISION_MANUAL")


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
