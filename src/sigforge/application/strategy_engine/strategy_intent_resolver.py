"""Certified candidate -> StrategyEngine -> TradeIntent (sole producer).

When a certified candidate is present, the executable TradeIntent MUST come
from the StrategyEngine decision, never from the legacy decision layer/PM council. This
resolver is the only bridge. Any missing/unknown input fails closed (None),
so a missing exit plan or equity produces NO intent.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sigforge.application.strategy_engine.authority import evaluate_strategy_authority
from sigforge.application.strategy_engine.contract import (
    ExitPlan,
    MarketContext,
    RiskContext as StrategyRiskContext,
)
from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.contracts.intent import TradeIntent

if TYPE_CHECKING:
    from sigforge.application.decision_store import DecisionStore
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry


@dataclass(frozen=True)
class EvidenceMeta:
    evidence_id: str | None
    model_version: str | None = None
    feature_version: str | None = None
    cost_model_version: str = "canonical-v1"
    sample_count: int | None = None
    confidence: Decimal | None = None


class StrategyIntentResolver:
    """Sole bridge: certified candidate -> StrategyDecision -> TradeIntent."""

    @staticmethod
    def certification_reference_valid(
        candidate: FirstOrderCandidate,
        decision_store: "DecisionStore | None" = None,
    ) -> bool:
        """Single-trust-root provenance check (canonical verifier)."""
        from sigforge.application.certification_provenance import (
            verify_certification_provenance,
        )

        verdict = verify_certification_provenance(candidate, decision_store)
        return verdict.ok

    def resolve(
        self,
        *,
        candidate: FirstOrderCandidate,
        market: MarketContext,
        equity_usdt: Decimal,
        exit_plan: ExitPlan | None,
        evidence: EvidenceMeta | None = None,
        engine: Any | None = None,
        decision_store: "DecisionStore | None" = None,
        strategy_registry: "ProductionStrategyRegistry | None" = None,
    ) -> TradeIntent | None:
        if not bool(getattr(candidate, "certified", False)):
            return None
        from sigforge.application.certification_provenance import (
            verify_certification_provenance,
        )

        provenance = verify_certification_provenance(candidate, decision_store)
        if not provenance.ok:
            return None
        if equity_usdt is None or equity_usdt <= 0:
            return None
        if exit_plan is None or not exit_plan.validate()[0]:
            return None
        from sigforge.layer7_evolution.alpha.strategy_candidate import (
            CandidateStatus,
            StrategyCandidate,
        )

        strategy_candidate = StrategyCandidate(
            candidate_id=candidate.candidate_id or candidate.strategy_id or "cand-unknown",
            strategy_id=candidate.strategy_id or "",
            model_version=(evidence.model_version if evidence else None) or (candidate.model_id or ""),
            feature_version=(evidence.feature_version if evidence else None) or "",
            dataset_version="",
            cost_model_version=(evidence.cost_model_version if evidence else None) or "canonical-v1",
            symbol=candidate.symbol,
            horizon=int(candidate.horizon or 0),
            direction=candidate.direction or "long",
            regime_scope="all",
            expected_gross_edge_bps=Decimal(str(candidate.gross_edge_bps)) if candidate.gross_edge_bps is not None else None,
            expected_cost_bps=Decimal(str(candidate.tca_bps)) if candidate.tca_bps is not None else None,
            expected_net_edge_bps=Decimal(str(candidate.net_edge_bps)) if candidate.net_edge_bps is not None else None,
            net_ci_low_bps=Decimal(str(candidate.ci_low_bps)) if candidate.ci_low_bps is not None and candidate.ci_low_bps != float("-inf") else None,
            net_ci_high_bps=Decimal(str(candidate.ci_high_bps)) if candidate.ci_high_bps is not None else None,
            sample_count=(evidence.sample_count if evidence else None) or 0,
            confidence=(evidence.confidence if evidence else None),
            evidence_id=(evidence.evidence_id if evidence else None) or candidate.evidence_fingerprint,
            created_at=datetime.now(timezone.utc),
            status=CandidateStatus.CERTIFIED if candidate.certified else CandidateStatus.EVALUATING,
        )
        risk = StrategyRiskContext(
            equity_usdt=equity_usdt,
            available_balance_usdt=equity_usdt,
            allowed_leverage=1,
            max_leverage=3,
        )
        # GAP-C (Production Governance Hardening): the certified candidate may
        # produce an intent ONLY while an ACTIVE, fresh, exact-identity record
        # exists in the durable Production Strategy Registry. Missing /
        # expired / superseded / revoked / mismatching registry state fails
        # closed. There is NO fallback to any in-memory authority.
        from sigforge.application.production_strategy_registry import (
            ProductionStrategyRegistry,
        )

        registry = (
            strategy_registry
            if strategy_registry is not None
            else ProductionStrategyRegistry.default()
        )
        effective_version = (
            evidence.model_version
            if evidence is not None and evidence.model_version
            else (candidate.model_id or "")
        )
        registry_record = registry.find_active(
            strategy_id=candidate.strategy_id or "",
            strategy_version=effective_version,
            candidate_id=candidate.candidate_id or "",
            certification_decision_ref=candidate.certification_decision_ref or "",
            certification_decision_fingerprint=candidate.certification_decision_fingerprint
            or "",
            evidence_fingerprint=candidate.evidence_fingerprint or "",
        )
        if registry_record is None:
            return None
        decision = evaluate_strategy_authority(
            candidate=strategy_candidate,
            market=market,
            risk=risk,
            engine=engine,
            risk_budget_pct=exit_plan.risk_budget_pct,
            stop_distance_pct=exit_plan.stop_distance_pct,
            take_profit_pct=exit_plan.take_profit_pct,
        )
        from sigforge.application.strategy_engine.contract import StrategyAction

        if decision.action not in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT):
            return None
        # Reverse traceability: the TradeIntent must carry the verified
        # CertificationDecision identity so fill -> intent -> decision ->
        # certification is provable without re-deriving the join.
        import dataclasses

        decision = dataclasses.replace(
            decision,
            certification_id=provenance.decision_id or None,
            strategy_id=candidate.strategy_id or None,
        )
        return strategy_decision_to_intent(
            decision,
            symbol=market.symbol,
            certification_decision_fingerprint=getattr(
                candidate, "certification_decision_fingerprint", None
            ),
        )
