"""M5 Agent Runtime package (WP0: flags / negative-path scaffolding only)."""

from sigforge.layer4_decision.runtime.flags import M5FlagState, resolve_m5_flags, validate_flag_closure

__all__ = [
    "M5FlagState",
    "resolve_m5_flags",
    "validate_flag_closure",
]
