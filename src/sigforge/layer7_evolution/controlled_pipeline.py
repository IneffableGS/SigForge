"""Controlled Config Pipeline — validate → approve → apply / rollback (C-M5-21/23).

Activate flag only permits entering the pipeline; never auto-Activate on Propose.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import (
    EvolutionClass,
    ProposalKind,
)

if TYPE_CHECKING:
    from sigforge.layer6_memory.facade import MemoryFacade


class PipelineError(PermissionError):
    """Raised when Controlled Pipeline stages are skipped or forbidden."""


@dataclass
class PipelineResult:
    version: str
    stage: str
    applied: bool = False
    message: str = ""


@dataclass
class _VersionPipelineState:
    validated: bool = False
    approved: bool = False
    approver: str | None = None
    applied: bool = False


class ControlledConfigPipeline:
    def __init__(
        self,
        registry: EvolutionRegistry,
        *,
        activate_enabled: bool = False,
        memory_facade: MemoryFacade | None = None,
    ) -> None:
        self._registry = registry
        self._activate_enabled = bool(activate_enabled)
        self._memory = memory_facade
        self._states: dict[str, _VersionPipelineState] = {}

    def validate(self, version: str) -> PipelineResult:
        update = self._require(version)
        if update.class_ is not EvolutionClass.PRODUCTION:
            raise PipelineError(
                f"Research version {version!r} cannot enter Production pipeline "
                "(explicit promote + PRODUCTION class required)"
            )
        if any(p.touches_approval_or_oms for p in update.proposals):
            raise PipelineError("update proposals touch OMS/Approval — rejected")
        st = self._states.setdefault(version, _VersionPipelineState())
        st.validated = True
        return PipelineResult(version=version, stage="VALIDATED", message="validated")

    def approve(self, version: str, *, approver: str) -> PipelineResult:
        st = self._require_state(version)
        if not st.validated:
            raise PipelineError("approve requires prior validate")
        if not (approver or "").strip():
            raise PipelineError("approver required")
        st.approved = True
        st.approver = approver.strip()
        return PipelineResult(
            version=version, stage="APPROVED", message=f"approved by {st.approver}"
        )

    def apply(self, version: str) -> PipelineResult:
        """Sync apply — pointer move + optional sync semantic skipped (use apply_async)."""
        st = self._require_state(version)
        if not self._activate_enabled:
            raise PipelineError(
                "PRODUCTION_ACTIVATE disabled — apply not allowed "
                "(Propose ≠ Activate; C-M5-23)"
            )
        if not st.validated:
            raise PipelineError("apply requires prior validate")
        if not st.approved:
            raise PipelineError("apply requires prior approval")
        self._registry.set_active_production(version)
        st.applied = True
        return PipelineResult(
            version=version,
            stage="APPLIED",
            applied=True,
            message="production pointer activated",
        )

    async def apply_async(self, version: str) -> PipelineResult:
        result = self.apply(version)
        if self._memory is not None:
            await self._maybe_semantic_upsert(version)
        return result

    def rollback(self, to_version: str) -> PipelineResult:
        """Move production pointer only — does not mutate EventStore/Ledger/OMS history."""
        update = self._require(to_version)
        if update.class_ is not EvolutionClass.PRODUCTION:
            raise PipelineError("rollback target must be PRODUCTION version")
        # Must have been applied at least once historically, or at least exist
        self._registry.set_active_production(to_version)
        return PipelineResult(
            version=to_version,
            stage="ROLLED_BACK",
            applied=True,
            message="production pointer rolled back (history immutable)",
        )

    async def _maybe_semantic_upsert(self, version: str) -> None:
        from sigforge.layer6_memory.layers import MemoryLayer
        from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

        update = self._require(version)
        assert self._memory is not None
        for prop in update.proposals:
            if prop.kind is not ProposalKind.SEMANTIC_UPSERT:
                continue
            text = str(prop.payload.get("text") or prop.payload.get("note") or "")
            if not text:
                continue
            await self._memory.write(
                MemoryLayer.SEMANTIC,
                MemoryDoc(
                    kind=MemoryKind.LONG,
                    text=text,
                    symbol=str(prop.payload.get("symbol") or ""),
                    metadata={
                        "evolution_version": version,
                        "proposal_kind": prop.kind.value,
                    },
                ),
                caller_role="evolution",
                correlation_id=version,
            )

    def _require(self, version: str):
        update = self._registry.get(version)
        if update is None:
            raise PipelineError(f"unknown version: {version}")
        return update

    def _require_state(self, version: str) -> _VersionPipelineState:
        self._require(version)
        return self._states.setdefault(version, _VersionPipelineState())
