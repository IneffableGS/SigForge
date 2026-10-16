"""Independent canonical StrategyDecision coordinator (approved A direction).

Single orchestration seam between the strategy engine and the canonical
persistence boundary:

1. engine ``REJECT`` decisions are returned unpersisted (fail-closed: no
   store write, no side effects, no authority consumed);
2. every other engine decision is delegated unchanged to
   ``produce_canonical_strategy_decision_from_evidence`` -- the existing
   producer owns authority resolution, evidence binding, validation before
   persist, and the store write;
3. the persisted decision is read back from the store and its canonical ID
   is verified before being returned.

Boundary contract: this entry never builds a TradeIntent, never touches
OMS/venue, grants no execution authority, and never mints an override for
any fail-closed producer or store refusal.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sigforge.application.production_strategy_decision import (
    produce_canonical_strategy_decision_from_evidence,
)
from sigforge.application.strategy_engine.contract import StrategyAction
from sigforge.application.canonical_confidence import (
    ConfidenceSource,
    produce_canonical_confidence,
)
from sigforge.application.canonical_expected_economics import (
    produce_expected_economics,
)
from sigforge.application.strategy_engine.authority import (
    decide_with_canonical_authority,
)
from sigforge.application.strategy_engine.contract import (
    EconomicOpportunityContext,
    MarketContext,
    ResearchAlphaContext,
    RiskContext,
    StrategyContext,
)
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer7_evolution.alpha.strategy_candidate import (
    CandidateStatus,
    StrategyCandidate,
)
from sigforge.application.strategy_engine.contract import StrategyDecision


class StrategyDecisionCoordinatorError(RuntimeError):
    """Fail-closed coordinator error (persistence/read-back mismatch)."""


def orchestrate_canonical_strategy_decision(
    *,
    engine_decision: StrategyDecision,
    evidence: Any,
    candidate: Any,
    certification_decision: Any,
    strategy_definition: Any,
    strategy_decision_store: Any,
    foundation_resolver: Any,
    canonical_adapter: Any,
    symbol: str,
    evidence_identity: Any | None = None,
    bound_evidence_package: Any | None = None,
    research_run: Any | None = None,
    canonical_sequence: Any | None = None,
    evidence_ledger: Any | None = None,
    mapping_store: Any | None = None,
    authority_registry: Any | None = None,
    authority: Any | None = None,
    clock: Any | None = None,
) -> StrategyDecision:
    """Orchestrate one canonical StrategyDecision cycle and return the
    persisted decision (canonical identity + ``strategy_decision_id``).

    ``engine_decision`` must be the StrategyDecision produced by the strategy
    engine under the authoritative context.  ``REJECT`` short-circuits before
    any persistence.  All binding inputs are forwarded unchanged to the
    producer, which remains the sole fail-closed authority for evidence
    binding and persistence.  A post-write read-back guarantees the returned
    decision identity is actually durable.
    """
    if getattr(engine_decision, "action", None) == StrategyAction.REJECT:
        return engine_decision

    persisted = produce_canonical_strategy_decision_from_evidence(
        engine_decision,
        evidence=evidence,
        candidate=candidate,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        strategy_decision_store=strategy_decision_store,
        foundation_resolver=foundation_resolver,
        canonical_adapter=canonical_adapter,
        symbol=symbol,
        evidence_identity=evidence_identity,
        bound_evidence_package=bound_evidence_package,
        research_run=research_run,
        canonical_sequence=canonical_sequence,
        evidence_ledger=evidence_ledger,
        mapping_store=mapping_store,
        authority_registry=authority_registry,
        authority=authority,
        clock=clock,
    )

    decision_id = getattr(persisted, "strategy_decision_id", None)
    if not decision_id:
        raise StrategyDecisionCoordinatorError(
            "STRATEGY_DECISION_PERSISTED_ID_MISSING"
        )
    try:
        read_back = strategy_decision_store.find_by_id(decision_id)
    except Exception as exc:  # noqa: BLE001 - read-back failure is fail-closed
        raise StrategyDecisionCoordinatorError(
            "STRATEGY_DECISION_READBACK_FAILED"
        ) from exc
    if getattr(read_back, "strategy_decision_id", None) != decision_id:
        raise StrategyDecisionCoordinatorError(
            "STRATEGY_DECISION_READBACK_MISMATCH"
        )
    return persisted


# ---------------------------------------------------------------------------
# DEV-09: real Market/Risk context intake (adapters over existing authorities;
# no new domain semantics -- provider designation remains HD-07/08/09).
# ---------------------------------------------------------------------------


def build_strategy_candidate(
    *,
    canonical_candidate: Any,
    evidence: Any,
    certification_decision: Any,
    strategy_definition: Any,
    evidence_trace_id: str,
    now: Any,
) -> StrategyCandidate:
    """Derive the engine's StrategyCandidate from the bound evidence using the
    existing canonical confidence/economics producers (Research-owned).  Fail
    closed on missing evidence and non-CERTIFIED certification decisions."""
    if evidence is None:
        raise StrategyDecisionCoordinatorError("STRATEGY_CANDIDATE_EVIDENCE_MISSING")
    if getattr(certification_decision, "decision", None) != "CERTIFIED":
        raise StrategyDecisionCoordinatorError("STRATEGY_CANDIDATE_NOT_CERTIFIED")
    confidence = produce_canonical_confidence(
        ConfidenceSource(
            net_edge_bps=evidence.net_edge_bps,
            ci_low_bps=evidence.ci_low,
            sample_count=evidence.sample_count,
        )
    )
    economics = produce_expected_economics(evidence)
    return StrategyCandidate(
        candidate_id=canonical_candidate.candidate_id,
        strategy_id=canonical_candidate.strategy_identity,
        model_version=strategy_definition.model_dependency_identity,
        feature_version=strategy_definition.feature_dependency_identity,
        dataset_version=canonical_candidate.evidence_identity_fingerprint,
        cost_model_version=canonical_candidate.economic_unit_version,
        symbol=canonical_candidate.symbol,
        horizon=canonical_candidate.horizon,
        direction=canonical_candidate.direction,
        regime_scope=canonical_candidate.regime_scope,
        expected_gross_edge_bps=economics.expected_gross_edge_bps,
        expected_cost_bps=economics.expected_cost_bps,
        expected_net_edge_bps=economics.expected_net_edge_bps,
        net_ci_low_bps=economics.net_edge_ci_low_bps,
        net_ci_high_bps=economics.net_edge_ci_high_bps,
        sample_count=evidence.sample_count,
        confidence=confidence,
        evidence_id=evidence_trace_id,
        created_at=now,
        status=CandidateStatus.CERTIFIED,
    )


def build_market_context(
    *, snapshot: MarketSnapshot | None, regime: str | None = None
) -> MarketContext:
    """Pass-through adaptation of an existing MarketSnapshot into the engine's
    MarketContext.  The authoritative provider designation remains HD-07."""
    if snapshot is None:
        raise StrategyDecisionCoordinatorError("ENGINE_MARKET_CONTEXT_MISSING")
    if not getattr(snapshot, "symbol", None):
        raise StrategyDecisionCoordinatorError("ENGINE_MARKET_SYMBOL_MISSING")
    if getattr(snapshot, "captured_at", None) is None:
        raise StrategyDecisionCoordinatorError("ENGINE_MARKET_TIMESTAMP_MISSING")
    regime_value = regime if regime is not None else None
    if regime_value is None:
        # HD-07 Plan A (R1): authoritative regime source = RegimeEngineV3,
        # computed from the same decision-time MarketSnapshot (same-source
        # provenance, deterministic).  A snapshot without OHLCV cannot yield a
        # determined regime -> fail-closed (no silent default masking).
        if not (getattr(snapshot, "ohlcv", None) or []):
            raise StrategyDecisionCoordinatorError(
                "ENGINE_MARKET_REGIME_UNDETERMINED"
            )
        from sigforge.layer2_forecast.regime_engine_v2 import (
            detect_regime_with_probability,
        )
        regime_value = detect_regime_with_probability(snapshot).dominant
    funding = getattr(snapshot, "funding_rate", None)
    return MarketContext(
        symbol=snapshot.symbol,
        timestamp=snapshot.captured_at,
        regime=regime_value,
        funding_rate=Decimal(str(funding)) if funding is not None else None,
    )


def build_risk_context_from_account(
    *,
    total_equity_usdt: Any | None,
    available_balance_usdt: Any | None = None,
    existing_exposure_usdt: Any | None = None,
) -> RiskContext:
    """HD-08 (user-decided 2026-10-13): the engine sizing base is TOTAL
    account equity.  ``available_balance_usdt`` (free) is carried separately
    and is NEVER an implicit substitute for total equity.  Total-equity
    UNKNOWN/missing/invalid is fail-closed (no silent fallback)."""
    if total_equity_usdt is None:
        raise StrategyDecisionCoordinatorError("ENGINE_RISK_TOTAL_EQUITY_UNKNOWN")
    equity = Decimal(str(total_equity_usdt))
    if not equity.is_finite() or equity <= 0:
        raise StrategyDecisionCoordinatorError("ENGINE_RISK_TOTAL_EQUITY_INVALID")
    available = (
        Decimal(str(available_balance_usdt))
        if available_balance_usdt is not None
        else None
    )
    exposure = (
        Decimal(str(existing_exposure_usdt))
        if existing_exposure_usdt is not None
        else Decimal('0')
    )
    return RiskContext(
        equity_usdt=equity,
        available_balance_usdt=available,
        existing_exposure_usdt=exposure,
    )
def orchestrate_from_engine_context(
    *,
    canonical_candidate: Any,
    evidence: Any,
    certification_decision: Any,
    strategy_definition: Any,
    market: MarketContext | None,
    risk: RiskContext | None,
    evidence_trace_id: str,
    evidence_identity: Any,
    bound_evidence_package: Any,
    research_run: Any,
    canonical_sequence: Any,
    evidence_ledger: Any,
    strategy_decision_store: Any,
    foundation_resolver: Any,
    canonical_adapter: Any,
    symbol: str,
    authority_registry: Any,
    economic_qualified: bool,
    execution_feasible: bool,
    now: Any,
    engine: Any | None = None,
    risk_budget_pct: Decimal | None = None,
    stop_distance_pct: Decimal | None = None,
    take_profit_pct: Decimal | None = None,
    mapping_store: Any | None = None,
) -> StrategyDecision:
    """Run the real strategy engine under the canonical authority gate with
    real Market/Risk context objects, then persist through the same producer
    seam as :func:`orchestrate_canonical_strategy_decision`.

    ``economic_qualified`` / ``execution_feasible`` are research/ops plane
    inputs supplied by their owners -- the coordinator never defaults them to
    True.  Engine ``REJECT`` decisions are returned unpersisted with their
    real rejection reasons; nothing here bypasses Policy/Risk/HITL."""
    if market is None or risk is None:
        raise StrategyDecisionCoordinatorError("ENGINE_CONTEXT_MISSING")
    strategy_candidate = build_strategy_candidate(
        canonical_candidate=canonical_candidate,
        evidence=evidence,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        evidence_trace_id=evidence_trace_id,
        now=now,
    )
    decision = decide_with_canonical_authority(
        candidate=strategy_candidate,
        market=market,
        risk=risk,
        canonical_candidate=canonical_candidate,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        economic_qualified=economic_qualified,
        execution_feasible=execution_feasible,
        authority_registry=authority_registry,
        authority_now=now,
        bound_evidence_package=bound_evidence_package,
        engine=engine,
        risk_budget_pct=risk_budget_pct,
        stop_distance_pct=stop_distance_pct,
        take_profit_pct=take_profit_pct,
    )
    if getattr(decision, "action", None) == StrategyAction.REJECT:
        return decision
    import dataclasses

    # decide_with_canonical_authority stamps `authority_id` on the engine
    # decision; the producer owns the only legal provenance binding and
    # requires clean content.  The stamp came from the same authority record
    # in the same cycle, so clearing the three staging fields here lets the
    # producer re-bind them from its own fail-closed resolution.
    clean = dataclasses.replace(
        decision,
        authority_id="",
        strategy_identity="",
        certification_decision_ref="",
    )
    return orchestrate_canonical_strategy_decision(
        engine_decision=clean,
        evidence=evidence,
        candidate=canonical_candidate,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        strategy_decision_store=strategy_decision_store,
        foundation_resolver=foundation_resolver,
        canonical_adapter=canonical_adapter,
        symbol=symbol,
        evidence_identity=evidence_identity,
        bound_evidence_package=bound_evidence_package,
        research_run=research_run,
        canonical_sequence=canonical_sequence,
        evidence_ledger=evidence_ledger,
        mapping_store=mapping_store,
        authority_registry=authority_registry,
        clock=lambda: now,
    )
