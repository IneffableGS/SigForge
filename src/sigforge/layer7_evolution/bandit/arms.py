from __future__ import annotations

# arm = strategy school; ids mirror layer4_decision/agents/schools.py agent_id
ARM_IDS: tuple[str, ...] = (
    "school_livermore",
    "school_turtle",
    "school_mean_reversion",
    "school_macro",
)
N_ARMS: int = len(ARM_IDS)
_INDEX = {arm: i for i, arm in enumerate(ARM_IDS)}


def arm_index(arm_id: str) -> int:
    return _INDEX[arm_id]