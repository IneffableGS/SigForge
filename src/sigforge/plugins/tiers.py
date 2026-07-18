from __future__ import annotations

from enum import IntEnum


class SandboxTier(IntEnum):
    """Sandbox isolation tier 0–3 (higher = more restricted I/O surface)."""

    TIER_0 = 0
    TIER_1 = 1
    TIER_2 = 2
    TIER_3 = 3
