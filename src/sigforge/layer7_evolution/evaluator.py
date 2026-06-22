from __future__ import annotations

from sigforge.layer7_evolution.schema import AgentAttribution, Evaluation, TradeOutcome


class TradeEvaluator:
    """Evaluate a single trade outcome and build agent attributions."""

    async def evaluate(self, trace_id: str, outcome: TradeOutcome) -> Evaluation:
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
        )

    def _build_attributions(self, outcome: TradeOutcome) -> list[AgentAttribution]:
        stats: dict[str, AgentAttribution] = {}
        side = outcome.side
        for agent_id, vote in outcome.agent_votes.items():
            bias = vote.get("bias", "neutral")
            confidence = float(vote.get("confidence", 0.0))
            aligned = (side == "long" and bias == "long") or (side == "short" and bias == "short")
            if agent_id not in stats:
                stats[agent_id] = AgentAttribution(agent_id=agent_id)
            if not aligned:
                continue
            entry = stats[agent_id]
            entry.aligned_trades += 1
            if outcome.pnl_pct > 0:
                entry.aligned_wins += 1
            entry.contribution_score += confidence * outcome.pnl_pct
        return [entry for entry in stats.values() if entry.aligned_trades > 0]
