from __future__ import annotations

# arm = strategy school; ids mirror layer4_decision/agents/schools.py agent_id
ARM_IDS: tuple[str, ...] = (
    "school_livermore",
    "school_turtle",
    "school_mean_reversion",
    "school_macro",
)
N_ARMS: int = len(ARM_IDS)
# Kept for evaluation-ledger replay, never recommended: these schools are not wired
# into the decision path and have no research evidence (HG-AUDIT-1025-09). Wiring
# one needs research evaluation first and a new Human Gate.
RESERVED_ARM_IDS: tuple[str, ...] = ("school_turtle", "school_mean_reversion")
SELECTABLE_ARM_IDS: tuple[str, ...] = tuple(a for a in ARM_IDS if a not in RESERVED_ARM_IDS)
_INDEX = {arm: i for i, arm in enumerate(ARM_IDS)}


def arm_index(arm_id: str) -> int:
    return _INDEX[arm_id]