from __future__ import annotations

from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.reflection import RuleBasedReflection
from sigforge.layer7_evolution.schema import ConfigPatch, TradeOutcome
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.layer6_memory.store import MemoryStore

_LAST_WEIGHT_PATCH: ConfigPatch | None = None


def get_last_weight_patch() -> ConfigPatch | None:
    return _LAST_WEIGHT_PATCH


class EvolutionService:
    def __init__(
        self,
        bus: EventBus | None = None,
        memory: MemoryStore | None = None,
        *,
        config_dir: str = "config",
        optimizer_dry_run: bool = False,
        optimizer_auto_apply: bool = True,
        optimizer_min_trades: int = 10,
    ) -> None:
        self._bus = bus
        self._memory = memory
        self._evaluator = TradeEvaluator()
        self._reflection = RuleBasedReflection()
        self._optimizer = RegimeWeightOptimizer(
            config_dir=config_dir,
            min_trades=optimizer_min_trades,
        )
        self._optimizer_dry_run = optimizer_dry_run
        self._optimizer_auto_apply = optimizer_auto_apply
        self._config_dir = config_dir
        self._evaluations: list = []

    def register(self, bus: EventBus) -> None:
        bus.subscribe(EventType.OUTCOME, self.handle_outcome)

    async def handle_outcome(self, event: Event) -> None:
        outcome = TradeOutcome.model_validate(event.payload)
        evaluation = await self._evaluator.evaluate(event.trace_id, outcome)
        self._evaluations.append(evaluation)

        reflection = await self._reflection.reflect(evaluation, outcome)
        if self._memory:
            agent_lines = []
            for agent_id, vote in (outcome.agent_votes or {}).items():
                if isinstance(vote, dict):
                    agent_lines.append(f"{agent_id}:{vote.get('bias')}@{vote.get('confidence')}")
            extra = f" agents=[{', '.join(agent_lines)}]" if agent_lines else ""
            await self._memory.write(
                MemoryKind.EXPERIENCE,
                MemoryDoc(
                    kind=MemoryKind.EXPERIENCE,
                    symbol=outcome.symbol,
                    text=f"outcome success={outcome.success} pnl={outcome.pnl_pct:.4f}{extra}",
                    metadata={
                        "trace_id": event.trace_id,
                        "agent_votes": outcome.agent_votes,
                        "regime": outcome.regime,
                    },
                ),
            )
            await self._memory.write(
                MemoryKind.REFLECTION,
                MemoryDoc(
                    kind=MemoryKind.REFLECTION,
                    symbol=outcome.symbol,
                    text=reflection.text,
                    metadata={"trace_id": event.trace_id},
                ),
            )

        if self._bus:
            await self._bus.publish(
                Event(
                    event_type=EventType.REFLECTION,
                    trace_id=event.trace_id,
                    source="layer7_evolution.service",
                    payload=reflection.model_dump(mode="json"),
                )
            )

        effective_dry_run = self._optimizer_dry_run or (not self._optimizer_auto_apply)
        patch = await self._optimizer.propose_update(
            self._evaluations[-5:],
            regime=outcome.regime or "ranging",
            dry_run=effective_dry_run,
        )
        global _LAST_WEIGHT_PATCH
        _LAST_WEIGHT_PATCH = patch
        if self._bus and patch.adjustments:
            await self._bus.publish(
                Event(
                    event_type=EventType.ALERT,
                    trace_id=event.trace_id,
                    source="layer7_evolution.optimizer",
                    payload={"config_patch": patch.model_dump(mode="json")},
                )
            )

    @property
    def evaluations(self):
        return list(self._evaluations)
