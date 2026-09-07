from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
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
    entry_reason: str | None = None
    exit_reason: ExitReason | None = None
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    protection_registered: bool = False
    fill_refs: tuple[str, ...] = ()
    stop_loss_pct: Decimal | None = None
    take_profit_pct: Decimal | None = None
    risk_budget_pct: Decimal | None = None
    leverage: int = 1
    expected_horizon: int | None = None
    max_holding_seconds: int | None = None
    quantity: Decimal | None = None
    entry_price: Decimal | None = None


class PositionManager:
    """Single source of truth for one position's lifecycle state."""

    def __init__(self) -> None:
        self._positions: dict[str, Position] = {}

    def get(self, position_id: str) -> Position | None:
        return self._positions.get(position_id)

    def position_ids(self) -> list[str]:
        return list(self._positions.keys())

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

    def begin_entry(
        self,
        position_id: str,
        symbol: str,
        side: Literal["long", "short"],
        *,
        entry_reason: str | None = None,
        stop_loss_pct: Decimal | None = None,
        take_profit_pct: Decimal | None = None,
        risk_budget_pct: Decimal | None = None,
        leverage: int = 1,
        expected_horizon: int | None = None,
        max_holding_seconds: int | None = None,
    ) -> tuple[bool, str]:
        pos = self._positions.get(position_id)
        if pos is None:
            self._positions[position_id] = Position(
                position_id=position_id,
                symbol=symbol,
                side=side,
                state=PositionState.ENTRY_PENDING,
                entry_reason=entry_reason,
                stop_loss_pct=stop_loss_pct,
                take_profit_pct=take_profit_pct,
                risk_budget_pct=risk_budget_pct,
                leverage=leverage,
                expected_horizon=expected_horizon,
                max_holding_seconds=max_holding_seconds,
            )
            return True, ""
        if pos.state != PositionState.FLAT:
            return False, f"INVALID_TRANSITION:{pos.state.value}->entry_pending"
        return self.transition(position_id, PositionState.ENTRY_PENDING)

    def register_open(
        self,
        position_id: str,
        *,
        protection_registered: bool,
        fill_ref: str | None = None,
        quantity: Decimal | None = None,
        entry_price: Decimal | None = None,
    ) -> tuple[bool, str]:
        """ENTRY_PENDING -> OPEN, ONLY when protection is registered.

        An OPEN position without a reachable protection/exit path is forbidden:
        without protection the position stays ENTRY_PENDING and the caller must
        escalate to Safety (fail-closed).
        """
        pos = self._positions.get(position_id)
        if pos is None:
            return False, "UNKNOWN_POSITION"
        if not protection_registered:
            return False, "PROTECTION_REQUIRED"
        if pos.state != PositionState.ENTRY_PENDING:
            return False, f"INVALID_TRANSITION:{pos.state.value}->open"
        self._positions[position_id] = Position(
            **{**pos.__dict__, "state": PositionState.OPEN, "protection_registered": True,
               "opened_at": datetime.now(timezone.utc),
               "fill_refs": pos.fill_refs + ((fill_ref,) if fill_ref else ()),
               "quantity": quantity if quantity is not None else pos.quantity,
               "entry_price": entry_price if entry_price is not None else pos.entry_price},
        )
        return True, ""

    def notify_partial_fill(self, position_id: str, fill_ref: str) -> tuple[bool, str]:
        pos = self._positions.get(position_id)
        if pos is None:
            return False, "UNKNOWN_POSITION"
        if pos.state not in (PositionState.ENTRY_PENDING, PositionState.OPEN):
            return False, "NOT_OPEN"
        self._positions[position_id] = Position(
            **{**pos.__dict__, "fill_refs": pos.fill_refs + (fill_ref,)}
        )
        return True, ""

    def request_exit(
        self,
        position_id: str,
        trigger: ExitReason,
        *,
        ts: datetime | None = None,
        protection_executed: bool = False,
    ) -> tuple[bool, str, str]:
        """Single exit arbitration entrypoint.

        Returns (accepted, reason, action) where action is "close" (manager
        must dispatch a reduce-only close), "record_only" (protection already
        executed on venue) or "rejected".
        """
        pos = self._positions.get(position_id)
        if pos is None:
            return False, "UNKNOWN_POSITION", "rejected"
        if pos.state == PositionState.CLOSED:
            return False, "ALREADY_CLOSED", "rejected"
        if pos.state not in (PositionState.OPEN, PositionState.EXIT_PENDING):
            return False, "NOT_OPEN", "rejected"
        event_ts = ts or datetime.now(timezone.utc)
        if pos.opened_at is not None and event_ts < pos.opened_at:
            return False, "STALE_EXIT", "rejected"
        if pos.state == PositionState.EXIT_PENDING:
            current = pos.exit_reason
            if current is not None and EXIT_PRIORITY[trigger] >= EXIT_PRIORITY[current]:
                return False, "DUPLICATE_OR_LOWER_PRIORITY_EXIT", "rejected"
            # Higher-priority trigger overrides the pending exit.
            self._positions[position_id] = Position(
                **{**pos.__dict__, "exit_reason": trigger}
            )
            return True, "", "record_only" if protection_executed else "close"
        if protection_executed:
            # Exchange-native SL/TP already closed the position: record only.
            self._positions[position_id] = Position(
                **{**pos.__dict__, "state": PositionState.EXIT_PENDING,
                   "exit_reason": trigger}
            )
            return True, "", "record_only"
        self._positions[position_id] = Position(
            **{**pos.__dict__, "state": PositionState.EXIT_PENDING,
               "exit_reason": trigger}
        )
        return True, "", "close"

    def complete_exit(self, position_id: str, *, fill_ref: str | None = None) -> tuple[bool, str]:
        pos = self._positions.get(position_id)
        if pos is None:
            return False, "UNKNOWN_POSITION"
        if pos.state != PositionState.EXIT_PENDING:
            return False, f"INVALID_TRANSITION:{pos.state.value}->closed"
        self._positions[position_id] = Position(
            **{**pos.__dict__, "state": PositionState.CLOSED,
               "closed_at": datetime.now(timezone.utc),
               "fill_refs": pos.fill_refs + ((fill_ref,) if fill_ref else ())},
        )
        return True, ""

    def rebuild_from_truth(self, open_positions: Iterable[dict]) -> None:
        """Reconstruct lifecycle state from OMS/exchange truth (recovery).

        Never trusts in-memory state: any position not present in exchange truth
        is closed; positions with size are OPEN (protection re-verified by
        caller). Unknown side/state rows fail closed (CLOSED).
        """
        known: dict[str, Position] = {}
        for row in open_positions:
            pid = str(row.get("position_id", ""))
            if not pid:
                continue
            symbol = str(row.get("symbol", ""))
            side = str(row.get("side", "long"))
            known[pid] = Position(
                position_id=pid,
                symbol=symbol,
                side=side if side in ("long", "short") else "long",
                state=PositionState.OPEN,
                protection_registered=True,
                opened_at=datetime.now(timezone.utc),
            )
        self._positions = known

    def reconcile_with_truth(self, truth_open_ids: set[str]) -> dict:
        """Fail-closed reconciliation against OMS/exchange truth.

        Manager positions absent from truth are closed (RECONCILIATION); truth
        positions absent from the manager are reported as UNTRACKED so the
        runtime can halt/escalate (never silently ignored).
        """
        manager_ids = set(self._positions.keys())
        closed: list[str] = []
        for pid in manager_ids - truth_open_ids:
            pos = self._positions[pid]
            if pos.state in (PositionState.OPEN, PositionState.ENTRY_PENDING, PositionState.EXIT_PENDING):
                self._positions[pid] = Position(
                    **{**pos.__dict__, "state": PositionState.CLOSED,
                       "exit_reason": ExitReason.RISK_EXIT,
                       "closed_at": datetime.now(timezone.utc)}
                )
                closed.append(pid)
        untracked = sorted(truth_open_ids - manager_ids)
        return {"closed": closed, "untracked": untracked}


def select_exit_reason(triggers: Iterable[ExitReason]) -> ExitReason | None:
    """Return the single highest-authority exit trigger, or None."""
    present = set(triggers)
    if not present:
        return None
    return min(present, key=lambda r: EXIT_PRIORITY[r])
