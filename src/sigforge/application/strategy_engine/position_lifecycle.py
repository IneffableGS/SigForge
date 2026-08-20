from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Iterable, Literal


class PositionState(StrEnum):
    FLAT = "flat"
    ENTRY_PENDING = "entry_pending"
    OPEN = "open"
    EXIT_PENDING = "exit_pending"
    CLOSED = "closed"


class ExitReason(StrEnum):
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    TRAILING_STOP = "trailing_stop"
    SIGNAL_REVERSAL = "signal_reversal"
    TIME_STOP = "time_stop"
    MAX_HOLDING = "max_holding"
    VOLATILITY_EXIT = "volatility_exit"
    RISK_EXIT = "risk_exit"
    EMERGENCY_FLATTEN = "emergency_flatten"
    LIQUIDATION_PROTECTION = "liquidation_protection"


# Lower number = higher authority.
EXIT_PRIORITY: dict[ExitReason, int] = {
    ExitReason.EMERGENCY_FLATTEN: 0,
    ExitReason.LIQUIDATION_PROTECTION: 1,
    ExitReason.RISK_EXIT: 2,
    ExitReason.STOP_LOSS: 3,
    ExitReason.TAKE_PROFIT: 4,
    ExitReason.TRAILING_STOP: 5,
    ExitReason.SIGNAL_REVERSAL: 6,
    ExitReason.VOLATILITY_EXIT: 7,
    ExitReason.TIME_STOP: 8,
    ExitReason.MAX_HOLDING: 9,
}


_VALID_TRANSITIONS: dict[PositionState, frozenset[PositionState]] = {
    PositionState.FLAT: frozenset({PositionState.ENTRY_PENDING}),
    PositionState.ENTRY_PENDING: frozenset({PositionState.OPEN, PositionState.CLOSED}),
    PositionState.OPEN: frozenset({PositionState.EXIT_PENDING, PositionState.CLOSED}),
    PositionState.EXIT_PENDING: frozenset({PositionState.CLOSED}),
    PositionState.CLOSED: frozenset(),
}


@dataclass(frozen=True)
class Position:
    position_id: str
    symbol: str
    side: Literal["long", "short"]
    state: PositionState = PositionState.FLAT


class PositionManager:
    """Single source of truth for one position's lifecycle state."""

    def __init__(self) -> None:
        self._positions: dict[str, Position] = {}

    def get(self, position_id: str) -> Position | None:
        return self._positions.get(position_id)

    def create(self, position_id: str, symbol: str, side: Literal["long", "short"]) -> Position:
        pos = Position(position_id=position_id, symbol=symbol, side=side, state=PositionState.FLAT)
        self._positions[position_id] = pos
        return pos

    def transition(self, position_id: str, to_state: PositionState) -> tuple[bool, str]:
        pos = self._positions.get(position_id)
        if pos is None:
            return False, "UNKNOWN_POSITION"
        if to_state not in _VALID_TRANSITIONS[pos.state]:
            return False, f"INVALID_TRANSITION:{pos.state.value}->{to_state.value}"
        self._positions[position_id] = Position(
            position_id=pos.position_id, symbol=pos.symbol, side=pos.side, state=to_state
        )
        return True, ""


def select_exit_reason(triggers: Iterable[ExitReason]) -> ExitReason | None:
    """Return the single highest-authority exit trigger, or None."""
    present = set(triggers)
    if not present:
        return None
    return min(present, key=lambda r: EXIT_PRIORITY[r])
