"""OutputLevelGate — annotate / promote / clear L3 (Runtime safety only; C-M5-7).

Does not perform Risk, Portfolio, Approval, or create TradeIntent.
"""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.contracts.ai_output import GovernanceLevel

# Conservative defaults for Legacy pipeline steps (Design §3.5)
_STEP_DEFAULTS: dict[str, GovernanceLevel] = {
    "analysts": GovernanceLevel.L1,
    "analyst": GovernanceLevel.L1,
    "debate": GovernanceLevel.L2,
    "dual_brain": GovernanceLevel.L2,
    "soft_risk": GovernanceLevel.L2,
    "risk": GovernanceLevel.L2,
    "portfolio_manager": GovernanceLevel.L2,
    "pm": GovernanceLevel.L2,
    "supervisor_entry": GovernanceLevel.L3,
}


@dataclass(frozen=True)
class PromoteResult:
    governance_level: GovernanceLevel
    promoted: bool
    reason: str
    correlation_id: str


def promote_to_l3_candidate(
    *,
    current: GovernanceLevel,
    reason: str,
    correlation_id: str,
) -> PromoteResult:
    """Explicit ≤L2 → L3 promote. No auto-promote from confidence/votes."""
    if current is GovernanceLevel.L3:
        return PromoteResult(
            governance_level=GovernanceLevel.L3,
            promoted=True,
            reason=reason,
            correlation_id=correlation_id,
        )
    if current is GovernanceLevel.L2:
        return PromoteResult(
            governance_level=GovernanceLevel.L3,
            promoted=True,
            reason=reason,
            correlation_id=correlation_id,
        )
    return PromoteResult(
        governance_level=current,
        promoted=False,
        reason=reason,
        correlation_id=correlation_id,
    )


class OutputLevelGate:
    """Runtime Gate hook for governance_level integrity only."""

    def default_level_for_step(self, step: str) -> GovernanceLevel:
        key = (step or "").strip().lower()
        return _STEP_DEFAULTS.get(key, GovernanceLevel.L1)

    def annotate(self, step: str, *, override: GovernanceLevel | None = None) -> GovernanceLevel:
        if override is not None:
            return override
        return self.default_level_for_step(step)

    def require_level_or_none(
        self, level: GovernanceLevel | None, *, required: GovernanceLevel
    ) -> GovernanceLevel | None:
        """Return level if it meets required; else None (no Risk / Policy)."""
        if level is None:
            return None
        if int(level) >= int(required):
            return level
        return None

    def clear_l3_on_abort(self, level: GovernanceLevel) -> GovernanceLevel:
        if level is GovernanceLevel.L3:
            return GovernanceLevel.L2
        return level
