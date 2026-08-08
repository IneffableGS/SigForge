"""Alpha Decision Service (Phase AL-3.4 runtime wiring + audit).

Thin orchestration over the AL-3 components: gateway (build), approval layer
decisions only). Every stage is projected into the DecisionLedger under
``ALPHA_DECISION*`` stages (CREATED / VALIDATED / APPROVED / REJECTED /
EXPIRED / INTENT_BUILT). Nothing here auto-approves or auto-executes; the
resulting TradeIntent still goes through ExecutionPipeline.
"""

from __future__ import annotations

from typing import Any, Callable

from sigforge.contracts.alpha_decision import AlphaDecision
from sigforge.layer7_evolution.alpha.capital_allocator import (
    CapitalAllocation,
    CapitalAllocationConstraint,
)
from sigforge.layer7_evolution.alpha.decision_approval import (
    AlphaDecisionIntentAdapter,
    DecisionApprovalLayer,
)
from sigforge.layer7_evolution.alpha.decision_gateway import (
    AlphaDecisionGateway,
)


class AlphaDecisionService:
    """Orchestrates the alpha decision lifecycle with audit projection."""

    def __init__(
        self,
        *,
        gateway: AlphaDecisionGateway | None = None,
        approval_layer: DecisionApprovalLayer | None = None,
        constraint: CapitalAllocationConstraint | None = None,
        adapter: AlphaDecisionIntentAdapter | None = None,
        ledger: Any | None = None,
        now_fn: Callable | None = None,
    ) -> None:
        self._gateway = gateway or AlphaDecisionGateway()
        self._approval = approval_layer or DecisionApprovalLayer(now_fn=now_fn)
        self._constraint = constraint or CapitalAllocationConstraint()
        self._adapter = adapter or AlphaDecisionIntentAdapter(
            constraint=self._constraint
        )
        self._ledger = ledger
        self._decisions: dict[str, AlphaDecision] = {}

    def build_decision(self, **kwargs: Any) -> AlphaDecision:
        """Build a decision and project CREATED (+ VALIDATED) audit facts.

        Idempotent: the deterministic ``event_id`` (decision_id:stage) and the
        DecisionLedger unique index prevent duplicate events across repeated
        analyze calls with the same decision.
        """

        decision = self._gateway.build(**kwargs)
        self._decisions[decision.decision_id] = decision
        self.record_audit(decision, stage="ALPHA_DECISION_CREATED")
        if decision.status.value == "validated":
            self.record_audit(decision, stage="ALPHA_DECISION_VALIDATED")
        return decision

    def submit_for_approval(self, decision_id: str) -> AlphaDecision:
        """Register a validated decision as pending human approval."""

        decision = self._require(decision_id)
        self._approval.submit(decision)
        self.record_audit(decision, stage="ALPHA_DECISION_SUBMITTED")
        return decision

    def approve(self, decision_id: str) -> AlphaDecision:
        """Explicit human approval: validated -> approved."""

        approved = self._approval.approve(decision_id)
        self._decisions[decision_id] = approved
        self.record_audit(approved, stage="ALPHA_DECISION_APPROVED")
        return approved

    def reject(self, decision_id: str) -> AlphaDecision:
        rejected = self._approval.reject(decision_id)
        self._decisions[decision_id] = rejected
        self.record_audit(rejected, stage="ALPHA_DECISION_REJECTED")
        return rejected

    def expire(self, decision_id: str) -> AlphaDecision:
        expired = self._approval.expire(decision_id)
        self._decisions[decision_id] = expired
        self.record_audit(expired, stage="ALPHA_DECISION_EXPIRED")
        return expired

    def to_intent(
        self,
        decision_id: str,
        *,
        equity_usdt: float | None = None,
    ) -> Any:
        """Build a TradeIntent from an APPROVED decision (boundary bridge)."""

        decision = self._require(decision_id)
        if decision.status.value != "approved":
            raise ValueError(
                f"decision {decision_id} not approved; cannot build intent"
            )
        capital = self._constraint.apply(decision, equity_usdt=equity_usdt)
        intent = self._adapter.to_trade_intent(decision, capital)
        self.record_audit(decision, stage="ALPHA_INTENT_BUILT")
        return intent

    def record_audit(
        self,
        decision: AlphaDecision,
        *,
        stage: str,
    ) -> int | None:
        """Idempotent DecisionLedger projection (event_id unique)."""

        if self._ledger is None:
            return None
        if self._ledger.has_stage(decision.decision_id, stage):
            return None
        return self._ledger.append(
            correlation_id=decision.decision_id,
            stage=stage,
            ref_id=decision.decision_id,
            payload=decision.model_dump(mode="json"),
            event_id=f"{decision.decision_id}:{stage}",
        )

    def get(self, decision_id: str) -> AlphaDecision | None:
        return self._decisions.get(decision_id)

    def list_pending(self) -> list[AlphaDecision]:
        return self._approval.list_pending()

    def _require(self, decision_id: str) -> AlphaDecision:
        decision = self._decisions.get(decision_id)
        if decision is None:
            raise KeyError(f"unknown decision: {decision_id}")
        return decision


def attach_alpha_decision_service(app: Any) -> AlphaDecisionService:
    """Idempotent runtime wiring: mount the service onto an app handle."""

    existing = getattr(app, "alpha_decision_service", None)
    if existing is not None:
        return existing
    service = AlphaDecisionService(ledger=getattr(app, "decision_ledger", None))
    app.alpha_decision_service = service
    return service
