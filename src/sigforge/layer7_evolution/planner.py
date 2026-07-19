"""Evolution Planner — propose only; never writes live config (C-M5-12/23)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from sigforge.layer7_evolution.evaluation_record import (
    EvaluationRecord,
    evaluation_meets_production_gate,
)
from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import (
    EvolutionClass,
    EvolutionProposal,
    EvolutionUpdate,
    ProposalKind,
)
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import ConfigPatch, Evaluation


class ProposalRejected(ValueError):
    """Raised when a proposal violates Evolution boundaries or Evaluation Gate."""


class EvolutionPlanner:
    """Produces versioned EvolutionUpdate; never Activate / never live write."""

    def __init__(
        self,
        *,
        registry: EvolutionRegistry,
        config_dir: str | Path = "config",
        min_trades: int = 1,
    ) -> None:
        self._registry = registry
        self._config_dir = Path(config_dir)
        self._optimizer = RegimeWeightOptimizer(
            config_dir=self._config_dir,
            min_trades=min_trades,
        )

    @staticmethod
    def patch_to_proposal(patch: ConfigPatch) -> EvolutionProposal:
        """Adapter: legacy ConfigPatch → EvolutionProposal (no apply)."""
        return EvolutionProposal(
            kind=ProposalKind.WEIGHT_TUNE,
            target=patch.target_file or "sigforge_regime_weights.yaml",
            payload={
                "regime": patch.regime,
                "adjustments": dict(patch.adjustments),
                "message": patch.message,
            },
            touches_live_config=True,
            touches_hard_risk=False,
            touches_approval_or_oms=False,
        )

    def propose(
        self,
        *,
        evaluations: list[Evaluation],
        records: list[EvaluationRecord],
        regime: str = "ranging",
        class_: EvolutionClass = EvolutionClass.RESEARCH,
        optimizer_auto_apply: bool = False,
        parent_version: str | None = None,
    ) -> EvolutionUpdate:
        """Build proposals from evaluations; always dry_run; never Activate (C-M5-23)."""
        del optimizer_auto_apply  # must never map to Activate
        if class_ is EvolutionClass.PRODUCTION:
            self._assert_production_gate(records)

        # Always dry_run — Planner must not write config files
        patch = self._dry_run_patch_sync(evaluations, regime=regime)
        proposals: list[EvolutionProposal] = []
        if patch.adjustments:
            proposals.append(self.patch_to_proposal(patch))

        return self.propose_from_proposals(
            proposals,
            records=records,
            class_=class_,
            parent_version=parent_version,
            message=patch.message,
        )

    async def propose_async(
        self,
        *,
        evaluations: list[Evaluation],
        records: list[EvaluationRecord],
        regime: str = "ranging",
        class_: EvolutionClass = EvolutionClass.RESEARCH,
        optimizer_auto_apply: bool = False,
        parent_version: str | None = None,
    ) -> EvolutionUpdate:
        del optimizer_auto_apply
        if class_ is EvolutionClass.PRODUCTION:
            self._assert_production_gate(records)
        patch = await self._optimizer.propose_update(
            evaluations, regime=regime, dry_run=True
        )
        proposals: list[EvolutionProposal] = []
        if patch.adjustments:
            proposals.append(self.patch_to_proposal(patch))
        return self.propose_from_proposals(
            proposals,
            records=records,
            class_=class_,
            parent_version=parent_version,
            message=patch.message,
        )

    def propose_from_proposals(
        self,
        proposals: list[EvolutionProposal],
        *,
        records: list[EvaluationRecord],
        class_: EvolutionClass = EvolutionClass.RESEARCH,
        parent_version: str | None = None,
        message: str = "",
    ) -> EvolutionUpdate:
        if class_ is EvolutionClass.PRODUCTION:
            self._assert_production_gate(records)

        for prop in proposals:
            if prop.touches_approval_or_oms:
                raise ProposalRejected(
                    "proposal touches_approval_or_oms is forbidden "
                    "(Evolution has no OMS/Approval authority)"
                )

        requires_ack = class_ is EvolutionClass.PRODUCTION or any(
            p.touches_hard_risk
            or p.touches_portfolio_constraint
            or p.touches_execution_param
            or p.touches_live_config
            for p in proposals
        )

        parent = parent_version
        if parent is None and self._registry.list_versions():
            parent = self._registry.list_versions()[-1].version

        version = f"ev-{uuid4().hex[:10]}"
        update = EvolutionUpdate(
            version=version,
            parent_version=parent,
            class_=class_,
            proposals=list(proposals),
            dry_run=True,
            requires_human_ack=requires_ack,
            evidence_refs=[r.evaluation_id for r in records],
            message=message,
        )
        return self._registry.append(update)

    def _assert_production_gate(self, records: list[EvaluationRecord]) -> None:
        if not records or not any(evaluation_meets_production_gate(r) for r in records):
            raise ProposalRejected(
                "Evaluation Gate: insufficient quality for PRODUCTION propose"
            )

    def _dry_run_patch_sync(
        self, evaluations: list[Evaluation], *, regime: str
    ) -> ConfigPatch:
        """Compute adjustments without writing files (mirrors optimizer dry_run)."""
        if len(evaluations) < self._optimizer._min_trades:  # noqa: SLF001
            return ConfigPatch(
                dry_run=True,
                message=f"评估数 {len(evaluations)} 不足最低 {self._optimizer._min_trades}",
            )
        all_attrs = []
        for ev in evaluations:
            all_attrs.extend(ev.agent_attributions)
        adjustments = self._optimizer._compute_adjustments(all_attrs)  # noqa: SLF001
        if not adjustments:
            return ConfigPatch(dry_run=True, message="无可用权重调整")
        return ConfigPatch(
            regime=regime,
            adjustments=adjustments,
            dry_run=True,
            message="预览模式，未写入配置",
        )
