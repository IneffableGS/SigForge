"""Execution Truth Plane — Truth Verified predicate (ETAS §3.2a)."""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer5_execution.recovery.position_sync import RecoveryState

_PAPERISH = frozenset({"paper", "research", "dry_run"})


@dataclass(frozen=True)
class TruthSnapshot:
    """Durable/evaluable snapshot for TRUTH_VERIFIED (ETAS §3.2a)."""

    recovery_state: RecoveryState | str
    opens_blocked: bool
    reconciliation_pass: bool
    immutable_fills_enabled: bool
    position_fetch_mode: str
    position_mode: str
    venue_connected: bool

    def recovery_state_value(self) -> str:
        state = self.recovery_state
        return state.value if isinstance(state, RecoveryState) else str(state)


def is_truth_verified(snap: TruthSnapshot) -> bool:
    """TRUTH_VERIFIED predicate — all conjuncts required."""
    return (
        snap.recovery_state_value() == RecoveryState.SYNCED.value
        and snap.opens_blocked is False
        and snap.reconciliation_pass is True
        and snap.immutable_fills_enabled is True
        and snap.position_fetch_mode == "futures_position"
        and snap.position_mode == "net_one_way"
        and snap.venue_connected is True
    )


def trading_opens_allowed(*, mode: str, snap: TruthSnapshot) -> bool:
    """Open-path eligibility for Truth Plane (ETAS §6.1)."""
    mode_key = str(mode).lower()
    if mode_key in _PAPERISH:
        return True
    return is_truth_verified(snap)
