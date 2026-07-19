"""AI output levels — Legacy enum (compat) + Target governance_level (C-M5-6)."""

from __future__ import annotations

from enum import Enum, IntEnum


class AiOutputLevel(str, Enum):
    """Legacy M1 enum — compatibility translation only; not governance authority."""

    RESEARCH = "RESEARCH"
    PREDICTION = "PREDICTION"
    SIGNAL = "SIGNAL"
    INTENT = "INTENT"


class GovernanceLevel(IntEnum):
    """Target AI Output Level L0–L3 (authoritative for gates)."""

    L0 = 0  # Observation
    L1 = 1  # Evidence
    L2 = 2  # Proposal
    L3 = 3  # Intent Candidate (≠ TradeIntent)


def to_governance_level(legacy: AiOutputLevel | str | None) -> GovernanceLevel:
    """Unique Adapter: Legacy AiOutputLevel → Target governance_level.

    Callers must consume the result; do not branch on raw AiOutputLevel for policy.
    """
    if legacy is None:
        return GovernanceLevel.L2
    value = legacy.value if isinstance(legacy, AiOutputLevel) else str(legacy)
    mapping = {
        AiOutputLevel.RESEARCH.value: GovernanceLevel.L1,
        AiOutputLevel.PREDICTION.value: GovernanceLevel.L1,
        AiOutputLevel.SIGNAL.value: GovernanceLevel.L2,
        AiOutputLevel.INTENT.value: GovernanceLevel.L3,
    }
    return mapping.get(value, GovernanceLevel.L2)
