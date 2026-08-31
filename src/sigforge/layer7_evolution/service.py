from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.application.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.evaluation_record import EvaluationRecord
from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import EvolutionUpdate
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.planner import EvolutionPlanner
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
        optimizer_use_probabilities: bool = False,
        agent_evaluation_enabled: bool = False,
        evolution_propose_enabled: bool = False,
    ) -> None:
        self._bus = bus
        self._memory = memory
        from sigforge.layer7_evolution.alpha.execution_quality import ExecutionQualityObserver
        self._config_dir = config_dir
        self._evaluator = TradeEvaluator(
            execution_quality_observer=ExecutionQualityObserver(
                bridge_path=str(Path(config_dir).parent / "data" / "sigforge_signals.db")
            )
        )
        self._reflection = RuleBasedReflection()
        self._optimizer = RegimeWeightOptimizer(
            config_dir=config_dir,
            min_trades=optimizer_min_trades,
            use_probabilities=optimizer_use_probabilities,
        )
        self._optimizer_dry_run = optimizer_dry_run
        self._optimizer_auto_apply = optimizer_auto_apply
        self._config_dir = config_dir
        self._agent_evaluation_enabled = bool(agent_evaluation_enabled)
        self._evolution_propose_enabled = bool(evolution_propose_enabled)
        self._evaluations: list = []
        self._evaluation_records: list[EvaluationRecord] = []
        self._evolution_registry = EvolutionRegistry()
        self._planner = EvolutionPlanner(
            registry=self._evolution_registry,
            config_dir=config_dir,
            min_trades=optimizer_min_trades,
            use_probabilities=optimizer_use_probabilities,
        )
        self._last_evolution_update: EvolutionUpdate | None = None

    def register(self, bus: EventBus) -> None:
        bus.subscribe(EventType.OUTCOME, self.handle_outcome)

    async def handle_outcome(self, event: Event) -> None:
        outcome = TradeOutcome.model_validate(event.payload)
        evaluation = await self._evaluator.evaluate(event.trace_id, outcome)
        self._evaluations.append(evaluation)

        if self._agent_evaluation_enabled:
            spine = to_outcome(outcome)
            record = await self._evaluator.evaluate_record(
                correlation_id=event.trace_id,
                symbol=outcome.symbol,
                outcome=outcome,
                spine_outcome=spine,
            )
            self._evaluation_records.append(record)
            reflection = await self._persist_target_memory(event.trace_id, evaluation, outcome)
        else:
            reflection = await self._reflection.reflect(evaluation, outcome)
            await self._persist_legacy_memory(event.trace_id, outcome, reflection)

        if self._bus:
            await self._bus.publish(
                Event(
                    event_type=EventType.REFLECTION,
                    trace_id=event.trace_id,
                    source="layer7_evolution.service",
                    payload=reflection.model_dump(mode="json"),
                )
            )

        global _LAST_WEIGHT_PATCH
        if self._evolution_propose_enabled:
            # Target path: versioned Proposal only — never live write / never Activate
            update = await self._planner.propose_async(
                evaluations=self._evaluations[-5:],
                records=self._evaluation_records[-5:],
                regime=outcome.regime or "ranging",
                optimizer_auto_apply=self._optimizer_auto_apply,  # ignored (C-M5-23)
            )
            self._last_evolution_update = update
            # Compat projection: dry-run ConfigPatch view of first weight proposal
            patch = ConfigPatch(
                dry_run=True,
                message=update.message or "evolution propose (dry_run)",
                adjustments=(
                    update.proposals[0].payload.get("adjustments", {})
                    if update.proposals
                    else {}
                ),
                regime=outcome.regime or "ranging",
            )
            _LAST_WEIGHT_PATCH = patch
            if self._bus:
                await self._bus.publish(
                    Event(
                        event_type=EventType.ALERT,
                        trace_id=event.trace_id,
                        source="layer7_evolution.planner",
                        payload={
                            "evolution_update": update.model_dump(
                                mode="json", by_alias=True
                            ),
                        },
                    )
                )
            return

        effective_dry_run = self._optimizer_dry_run or (not self._optimizer_auto_apply)
        patch = await self._optimizer.propose_update(
            self._evaluations[-5:],
            regime=outcome.regime or "ranging",
            dry_run=effective_dry_run,
        )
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

    async def _persist_target_memory(
        self,
        trace_id: str,
        evaluation,
        outcome: TradeOutcome,
    ):
        """Episodic via MemoryFacade — outcome + reflector roles (C-M5-10)."""
        from sigforge.layer6_memory.facade import MemoryFacade
        from sigforge.layer6_memory.layers import MemoryLayer

        if not self._memory:
            return await self._reflection.reflect(evaluation, outcome)

        facade = MemoryFacade(self._memory)
        agent_lines = []
        for agent_id, vote in (outcome.agent_votes or {}).items():
            if isinstance(vote, dict):
                agent_lines.append(f"{agent_id}:{vote.get('bias')}@{vote.get('confidence')}")
        extra = f" agents=[{', '.join(agent_lines)}]" if agent_lines else ""
        await facade.write(
            MemoryLayer.EPISODIC,
            MemoryDoc(
                kind=MemoryKind.EXPERIENCE,
                symbol=outcome.symbol,
                text=f"outcome success={outcome.success} pnl={outcome.pnl_pct:.4f}{extra}",
                metadata={
                    "trace_id": trace_id,
                    "agent_votes": outcome.agent_votes,
                    "regime": outcome.regime,
                },
            ),
            caller_role="outcome",
            correlation_id=trace_id,
            symbol=outcome.symbol,
        )
        return await self._reflection.persist_episodic(
            evaluation,
            outcome,
            facade=facade,
            correlation_id=trace_id,
        )

    async def _persist_legacy_memory(self, trace_id: str, outcome: TradeOutcome, reflection) -> None:
        if not self._memory:
            return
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
                    "trace_id": trace_id,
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
                metadata={"trace_id": trace_id},
            ),
        )

    @property
    def evaluations(self):
        return list(self._evaluations)

    @property
    def evaluation_records(self) -> list[EvaluationRecord]:
        return list(self._evaluation_records)

    @property
    def evolution_registry(self) -> EvolutionRegistry:
        return self._evolution_registry

    @property
    def last_evolution_update(self) -> EvolutionUpdate | None:
        return self._last_evolution_update
