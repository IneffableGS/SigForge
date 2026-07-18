from __future__ import annotations

from enum import StrEnum


class TradingState(StrEnum):
    NORMAL = "normal"
    REDUCING = "reducing"
    HALTED = "halted"
