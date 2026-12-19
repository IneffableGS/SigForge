"""Common holding and exit semantics for research fills and their labels."""
from __future__ import annotations

from types import MappingProxyType

HORIZONS = MappingProxyType({"INTRA": (4, 12, 24), "CS": (24, 72, 168)})
BASELINE_RULES = ("FIXED", "RANK_BUFFER")
EXIT_RULES = MappingProxyType({
    "INTRA": (*BASELINE_RULES, "FIXED_2R", "STRUCTURE", "ATR_TRAIL"),
    "CS": BASELINE_RULES,
})
