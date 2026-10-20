"""Hourly research / strategy-decision cycle (Gate 1 mainline, 2026-09-16).

One closed 1H bar -> rolling 1H/30D research window -> causal features ->
(only when a Certified Strategy Version is supplied) StrategyDecision ->
TradeIntent.

Hard boundaries (enforced by construction and by tests):

* never imports ``layer5_execution`` / OMS / Policy / approval;
* never places an order and never touches the execution pipeline;
* returns *objects* (``StrategyDecision`` / ``TradeIntent``); driving the frozen
  spine (Policy -> Safety/HITL -> OMS) remains the operator/CLI's job;
* research can never reach a venue: there is no order path in this module.

Certification is NOT re-run here. Market data can never create or renew a
certified strategy version; it only supplies the market context for a decision
under an already-certified binding.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Sequence

from sigforge.application.strategy_authority import CertifiedStrategyVersion
from sigforge.application.strategy_engine.authority import evaluate_strategy_authority
from sigforge.application.strategy_engine.contract import (
    ExitPlan,
    MarketContext,
    RiskContext as StrategyRiskContext,
    StrategyAction,
)
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent,
)
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.contracts.intent import TradeIntent
from sigforge.layer7_evolution.alpha.strategy_candidate import (
    CandidateStatus,
    StrategyCandidate,
)
from sigforge.layer7_evolution.research.features import build_causal_frame
from sigforge.layer7_evolution.research.governance import dataset_fingerprint
from sigforge.layer7_evolution.research.rolling_window import (
    DEFAULT_MAX_STALENESS_MS,
    DEFAULT_WINDOW_BARS,
    RollingWindow,
    RollingWindowError,
    build_rolling_window,
)

if TYPE_CHECKING:
    from sigforge.application.decision_store import DecisionStore

ACTION_NO_CERTIFIED_STRATEGY = "NO_CERTIFIED_STRATEGY"
ACTION_NO_DECISION = "NO_DECISION"
ACTION_HOLD = "HOLD"
ACTION_OPEN = "OPEN"
ACTION_REJECT = "REJECT"

REASON_MISSING_MARKET_CONTEXT = "MISSING_MARKET_CONTEXT_OR_EXIT_PLAN"
REASON_BINDING_INVALID = "CERTIFIED_STRATEGY_BINDING_INVALID"
REASON_INTENT_FAIL_CLOSED = "INTENT_ADAPTER_FAIL_CLOSED"


@dataclass(frozen=True)
class HourlyResearchContext:
    """Research context for one closed 1H bar (features + provenance)."""

    window: RollingWindow
    feature_fingerprint: str
    momentum_20: float | None
    volatility_20: float | None
    regime: str
    as_of_utc: str

    def manifest(self) -> dict[str, Any]:
        return {
            "window_fingerprint": self.window.fingerprint,
            "symbol": self.window.symbol,
            "timeframe": self.window.timeframe,
            "window_end_ms": self.window.window_end_ms,
            "bar_count": self.window.bar_count,
            "momentum_20": self.momentum_20,
            "volatility_20": self.volatility_20,
            "regime": self.regime,
        }


@dataclass(frozen=True)
class HourlyCycleResult:
    """Fail-closed outcome of one hourly cycle."""

    action: str
    reason: str
    context: HourlyResearchContext | None = None
    decision: Any | None = None
    intent: TradeIntent | None = None
    strategy_version_id: str | None = None


def build_hourly_context(
    bars: Sequence[Any],
    *,
    symbol: str,
    as_of_ms: int,
    source: str,
    source_identity: str = "",
    window_bars: int = DEFAULT_WINDOW_BARS,
    max_staleness_ms: int = DEFAULT_MAX_STALENESS_MS,
) -> HourlyResearchContext:
    """Assemble window + causal features for one closed 1H boundary."""
    window = build_rolling_window(
        bars,
        symbol=symbol,
        as_of_ms=as_of_ms,
        source=source,
        source_identity=source_identity,
        window_bars=window_bars,
        max_staleness_ms=max_staleness_ms,
    )
    frame = build_causal_frame(list(window.bars))
    row = frame.iloc[-1]
    momentum = float(row["momentum_20"])
    volatility = float(row["volatility_20"])
    regime = str(row["regime"])
    feature_fingerprint = dataset_fingerprint(
        {
            "window_fingerprint": window.fingerprint,
            "feature_version": "1h-rolling-30d-v1",
            "momentum_20": momentum,
            "volatility_20": volatility,
            "regime": regime,
        }
    )
    as_of_utc = datetime.fromtimestamp(
        window.window_end_ms / 1000.0, tz=timezone.utc
    ).isoformat()
    return HourlyResearchContext(
        window=window,
        feature_fingerprint=feature_fingerprint,
        momentum_20=momentum,
        volatility_20=volatility,
        regime=regime,
        as_of_utc=as_of_utc,
    )


def _strategy_candidate(
    version: CertifiedStrategyVersion,
    evidence: EvidenceMeta | None,
) -> StrategyCandidate:
    """Mirror the sanctioned resolver's certified-candidate mapping.

    Called ONLY after the binding (which reuses
    ``StrategyIntentResolver.certification_reference_valid``) has been
    validated; the single strategy authority remains
    ``evaluate_strategy_authority`` -> ``StrategyEngine``.

    Evidence facts (``sample_count`` / ``confidence`` / versions) are taken
    verbatim from the supplied certified ``EvidenceMeta`` and are NEVER invented:
    without them the candidate carries ``sample_count=0`` and the engine
    rejects the decision fail-closed.
    """
    candidate = version.candidate
    sample_count = (evidence.sample_count if evidence else None) or 0
    confidence = evidence.confidence if evidence else None
    return StrategyCandidate(
        candidate_id=candidate.strategy_id or "cand-unknown",
        strategy_id=candidate.strategy_id or "",
        model_version=(evidence.model_version if evidence else None)
        or version.model_version,
        feature_version=(evidence.feature_version if evidence else None)
        or version.feature_version,
        dataset_version="",
        cost_model_version=(evidence.cost_model_version if evidence else None)
        or "canonical-v1",
        symbol=candidate.symbol,
        horizon=int(candidate.horizon or 0),
        direction=candidate.direction or "long",
        regime_scope="all",
        expected_gross_edge_bps=Decimal(str(candidate.gross_edge_bps)),
        expected_cost_bps=Decimal(str(candidate.tca_bps)),
        expected_net_edge_bps=Decimal(str(candidate.net_edge_bps)),
        net_ci_low_bps=Decimal(str(candidate.ci_low_bps)),
        net_ci_high_bps=(
            Decimal(str(candidate.ci_high_bps))
            if candidate.ci_high_bps is not None
            else None
        ),
        sample_count=sample_count,
        confidence=confidence,
        evidence_id=(evidence.evidence_id if evidence else None)
        or str(candidate.evidence_fingerprint or ""),
        created_at=datetime.now(timezone.utc),
        status=CandidateStatus.CERTIFIED,
    )


def run_hourly_cycle(
    *,
    bars: Sequence[Any],
    symbol: str,
    as_of_ms: int,
    source: str,
    source_identity: str = "",
    certified_version: CertifiedStrategyVersion | None = None,
    market: MarketContext | None = None,
    risk: StrategyRiskContext | None = None,
    exit_plan: ExitPlan | None = None,
    evidence: EvidenceMeta | None = None,
    window_bars: int = DEFAULT_WINDOW_BARS,
    max_staleness_ms: int = DEFAULT_MAX_STALENESS_MS,
    decision_store: "DecisionStore | None" = None,
) -> HourlyCycleResult:
    """One hourly cycle: window -> features -> (certified) decision -> intent."""
    try:
        context = build_hourly_context(
            bars,
            symbol=symbol,
            as_of_ms=as_of_ms,
            source=source,
            source_identity=source_identity,
            window_bars=window_bars,
            max_staleness_ms=max_staleness_ms,
        )
    except RollingWindowError as exc:
        return HourlyCycleResult(action=ACTION_NO_DECISION, reason=exc.reason)

    if certified_version is None:
        return HourlyCycleResult(
            action=ACTION_NO_CERTIFIED_STRATEGY,
            reason="no certified strategy version supplied",
            context=context,
        )

    if not certified_version.is_active():
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_BINDING_INVALID,
            context=context,
        )
    if not certified_version.matches_candidate(certified_version.candidate):
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_BINDING_INVALID,
            context=context,
        )
    if not StrategyIntentResolver.certification_reference_valid(
        certified_version.candidate, decision_store
    ):
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_BINDING_INVALID,
            context=context,
        )
    if market is None or risk is None or exit_plan is None:
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_MISSING_MARKET_CONTEXT,
            context=context,
        )
    if risk.equity_usdt is None or risk.equity_usdt <= 0:
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_MISSING_MARKET_CONTEXT,
            context=context,
        )

    decision = evaluate_strategy_authority(
        candidate=_strategy_candidate(certified_version, evidence),
        market=market,
        risk=risk,
        engine=None,
        risk_budget_pct=exit_plan.risk_budget_pct,
        stop_distance_pct=exit_plan.stop_distance_pct,
        take_profit_pct=exit_plan.take_profit_pct,
    )
    version_id = certified_version.version_id

    if decision.action not in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT):
        action = (
            ACTION_HOLD
            if decision.action is StrategyAction.HOLD
            else ACTION_REJECT
        )
        return HourlyCycleResult(
            action=action,
            reason=str(
                getattr(decision, "rejection_reason", None)
                or decision.decision_reason
                or "no open decision"
            ),
            context=context,
            decision=decision,
            strategy_version_id=version_id,
        )

    intent = strategy_decision_to_intent(
        decision,
        symbol=market.symbol,
        intent_source=None,
    )
    if intent is None:
        return HourlyCycleResult(
            action=ACTION_NO_DECISION,
            reason=REASON_INTENT_FAIL_CLOSED,
            context=context,
            decision=decision,
            strategy_version_id=version_id,
        )
    return HourlyCycleResult(
        action=ACTION_OPEN,
        reason=decision.decision_reason or "certified strategy open decision",
        context=context,
        decision=decision,
        intent=intent,
        strategy_version_id=version_id,
    )
