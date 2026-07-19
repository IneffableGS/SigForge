from __future__ import annotations

from typing import TYPE_CHECKING

from sigforge.layer7_evolution.schema import Evaluation, Reflection, TradeOutcome

if TYPE_CHECKING:
    from sigforge.layer6_memory.facade import MemoryFacade


class RuleBasedReflection:
    """Offline reflection without LLM — writes actionable lessons."""

    async def reflect(self, evaluation: Evaluation, outcome: TradeOutcome) -> Reflection:
        lessons: list[str] = []
        if evaluation.hit:
            lessons.append("决策与结果方向一致，保留当前 analyst 权重倾向")
        else:
            lessons.append("结果未达预期，降低高置信但方向错误的 agent 权重")
        if outcome.pnl_pct < -0.01:
            lessons.append("亏损超过 1%，复盘止损与仓位 sizing")
        if not outcome.agent_votes:
            lessons.append("缺少 agent_votes，后续 outcome 需携带完整投票链")

        text = f"[{outcome.symbol}] {evaluation.summary}. " + "；".join(lessons)
        return Reflection(
            trace_id=evaluation.trace_id,
            symbol=evaluation.symbol,
            text=text,
            lessons=lessons,
        )

    async def persist_episodic(
        self,
        evaluation: Evaluation,
        outcome: TradeOutcome,
        *,
        facade: MemoryFacade,
        correlation_id: str,
    ) -> Reflection:
        """Write reflection to Episodic only (C-M5-10); never Semantic."""
        from sigforge.layer6_memory.layers import MemoryLayer
        from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

        reflection = await self.reflect(evaluation, outcome)
        await facade.write(
            MemoryLayer.EPISODIC,
            MemoryDoc(
                kind=MemoryKind.REFLECTION,
                symbol=outcome.symbol,
                text=reflection.text,
                metadata={
                    "trace_id": correlation_id,
                    "lessons": list(reflection.lessons),
                },
            ),
            caller_role="reflector",
            correlation_id=correlation_id,
            symbol=outcome.symbol,
            source_agent_id="reflector",
        )
        return reflection
