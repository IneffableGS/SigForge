from __future__ import annotations

from typing import Any

from sigforge.contracts.outcome import Outcome
from sigforge.layer7_evolution.evaluation_record import (
    EvaluationMetrics,
    EvaluationRecord,
)
from sigforge.layer7_evolution.schema import AgentAttribution, Evaluation, TradeOutcome


class TradeEvaluator:
    """Evaluate a single trade outcome and build agent attributions."""

    def __init__(self, *, execution_quality_observer=None) -> None:
        self._execution_quality_observer = execution_quality_observer

    async def evaluate(self, trace_id: str, outcome: TradeOutcome) -> Evaluation:
        # Legacy TradeOutcome schema keeps float pnl_pct semantics (boundary);
        # modern EvaluationRecord path is None-safe for UNKNOWN realized pnl.
        hit = outcome.success and outcome.pnl_pct >= 0
        attributions = self._build_attributions(outcome)
        summary = (
            f"{outcome.symbol} {'win' if hit else 'loss/neutral'} "
            f"pnl_pct={outcome.pnl_pct:.4f} success={outcome.success}"
        )
        return Evaluation(
            trace_id=trace_id,
            symbol=outcome.symbol,
            hit=hit,
            pnl_pct=outcome.pnl_pct,
            success=outcome.success,
            agent_attributions=attributions,
            summary=summary,
            regime=outcome.regime,
            regime_probability=outcome.regime_probability,
        )

    async def evaluate_record(
        self,
        *,
        correlation_id: str,
        symbol: str,
        outcome: TradeOutcome | None = None,
        spine_outcome: Outcome | None = None,
        cost: dict[str, Any] | None = None,
        governance: dict[str, Any] | None = None,
    ) -> EvaluationRecord:
        """Build Target EvaluationRecord from Outcome/Ledger facts + cost/trace.

        Does not accept Memory as a trade-fact source (C-M5-9).
        """
        trade = outcome
        hit: bool | None = None
        pnl_pct: float | None = None
        attributions: list[AgentAttribution] = []
        summary = ""

        if trade is not None:
            legacy = await self.evaluate(correlation_id, trade)
            hit = legacy.hit
            pnl_pct = legacy.pnl_pct
            attributions = list(legacy.agent_attributions)
            summary = legacy.summary
        elif spine_outcome is not None:
            success = bool(spine_outcome.success)
            pnl = (
                float(spine_outcome.pnl_pct)
                if spine_outcome.pnl_pct is not None
                else None
            )
            hit = success and pnl >= 0 if pnl is not None else None
            pnl_pct = pnl
            summary = (
                f"{symbol} spine outcome success={success} pnl_pct={pnl:.4f}"
                if pnl is not None
                else f"{symbol} spine outcome success={success} pnl=UNKNOWN"
            )

        cost = cost or {}
        gov = governance or {}
        tokens_in = int(cost.get("llm_tokens_in", cost.get("tokens_in", 0)) or 0)
        tokens_out = int(cost.get("llm_tokens_out", cost.get("tokens_out", 0)) or 0)
        tool_calls = int(cost.get("tool_calls", 0) or 0)
        total_tokens = tokens_in + tokens_out
        cost_per_decision = float(total_tokens + tool_calls * 10) if (
            total_tokens or tool_calls
        ) else None
        cost_efficiency = None
        if cost_per_decision is not None and cost_per_decision > 0 and hit is not None:
            cost_efficiency = (1.0 if hit else 0.0) / cost_per_decision

        evidence = None
        if spine_outcome is not None and spine_outcome.alpha_quality is not None:
            evidence = float(spine_outcome.alpha_quality)
        elif hit is not None:
            evidence = 0.7 if hit else 0.3

        metrics = EvaluationMetrics(
            evidence_quality=evidence,
            hit=hit,
            pnl_pct=pnl_pct,
            prediction_accuracy=(
                float(spine_outcome.prediction_accuracy)
                if spine_outcome and spine_outcome.prediction_accuracy is not None
                else None
            ),
            cost_efficiency=cost_efficiency,
            cost_per_decision=cost_per_decision,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            tool_calls=tool_calls,
            risk_decision_quality=(
                float(spine_outcome.risk_decision_quality)
                if spine_outcome and spine_outcome.risk_decision_quality is not None
                else None
            ),
            execution_quality=self._resolve_execution_quality(
                spine_outcome, symbol
            ),
            promoted_to_l3=gov.get("promoted_to_l3"),
            supervisor_rejected=gov.get("supervisor_rejected"),
            aborted=gov.get("aborted"),
        )

        return EvaluationRecord(
            correlation_id=correlation_id,
            symbol=symbol,
            outcome_ref=spine_outcome.outcome_id if spine_outcome else None,
            metrics=metrics,
            agent_attributions=attributions,
            summary=summary,
        )

    def _resolve_execution_quality(
        self,
        spine_outcome: Outcome | None,
        symbol: str,
    ) -> float | None:
        """Resolve execution quality from spine outcome or fill records (ADR-0306).

        If spine_outcome already has execution_quality, use it.
        Otherwise, if an ExecutionQualityObserver is configured, read fill records.
        """
        if spine_outcome is not None and spine_outcome.execution_quality is not None:
            return float(spine_outcome.execution_quality)
        if self._execution_quality_observer is not None:
            obs = self._execution_quality_observer.observe(symbol=symbol)
            if obs.sample_count > 0:
                return obs.to_scorecard_value()
        return None

    def _build_attributions(self, outcome: TradeOutcome) -> list[AgentAttribution]:
        stats: dict[str, AgentAttribution] = {}
        side = outcome.side
        for agent_id, vote in outcome.agent_votes.items():
            bias = vote.get("bias", "neutral")
            confidence = float(vote.get("confidence", 0.0))
            aligned = (side == "long" and bias == "long") or (side == "short" and bias == "short")
            if agent_id not in stats:
                stats[agent_id] = AgentAttribution(agent_id=agent_id, regime=outcome.regime)
            if not aligned:
                continue
            entry = stats[agent_id]
            entry.aligned_trades += 1
            if outcome.pnl_pct > 0:
                entry.aligned_wins += 1
            entry.contribution_score += confidence * outcome.pnl_pct
        return [entry for entry in stats.values() if entry.aligned_trades > 0]
