"""P0 Emergency Gate — thin latch module (Task C1).

When ``repository`` is provided, delegates to KillSwitch (Phase 2B-3) so
HALT is durable via Safety State Machine.

Never auto-clears; requires explicit human call to clear_emergency() / resume.
Flag: execution.emergency_gate_v0 (default OFF).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sigforge.persistence.repository import Repository


@dataclass
class EmergencyState:
    active: bool
    reason: str = ""
    promotion_locked: bool = False


def activate_emergency(
    context,
    reason: str,
    *,
    repository: Repository | None = None,
) -> EmergencyState:
    """Latch kill_switch=True, trading_state=HALTED, promotion_locked=True."""
    from sigforge.contracts.trading_state import TradingState

    if repository is not None:
        from sigforge.layer5_execution.safety.kill import KillSwitch

        ks = KillSwitch(repository)
        ks.trigger(reason=reason, source="emergency_gate", operator="system")
        ks.apply_to_context(context)
        context.promotion_locked = True
        context.emergency_reason = reason
        return EmergencyState(active=True, reason=reason, promotion_locked=True)

    context.kill_switch = True
    context.trading_state = TradingState.HALTED
    context.promotion_locked = True
    context.emergency_reason = reason
    return EmergencyState(active=True, reason=reason, promotion_locked=True)


def clear_emergency(
    context,
    *,
    repository: Repository | None = None,
) -> EmergencyState:
    """Explicit human-only clear. Never call automatically.

    Without repository (legacy): clears kill in memory → NORMAL label;
    promotion_locked stays True.

    With repository: does **not** resume to NORMAL (use KillSwitch.resume).
    Moves toward RECOVERY so opens stay blocked until explicit resume.
    """
    from sigforge.contracts.trading_state import TradingState

    if repository is not None:
        from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
        from sigforge.layer5_execution.safety.state import IllegalTransitionError
        from sigforge.layer5_execution.safety.store import save_safety_snapshot

        sm = SafetyStateMachine(repository)
        if sm.state == SafetyState.REDUCING:
            sm.transition(
                SafetyState.HALTED,
                reason="clear_abort_reducing",
                source="emergency_gate",
            )
        if sm.state in (SafetyState.HALTED, SafetyState.EMERGENCY):
            try:
                sm.transition(
                    SafetyState.RECOVERY,
                    reason="clear_emergency",
                    source="emergency_gate",
                )
            except IllegalTransitionError:
                pass
        sm.snapshot.promotion_locked = True
        save_safety_snapshot(repository, sm.snapshot)
        sm.apply_to_context(context)
        context.promotion_locked = True
        return EmergencyState(
            active=sm.opens_allowed is False,
            reason="",
            promotion_locked=True,
        )

    context.kill_switch = False
    context.trading_state = TradingState.NORMAL
    return EmergencyState(active=False, reason="", promotion_locked=context.promotion_locked)


def is_emergency_active(context) -> bool:
    """True when kill_switch is latched on the context."""
    return bool(getattr(context, "kill_switch", False))


def hydrate_trading_context_from_safety(context, repository: Repository) -> None:
    """Load durable Safety state onto TradingContext (boot / bind).

    No-op when no ``safety_state`` has been persisted yet — does not invent
    NORMAL over an in-memory kill latch.
    """
    if repository.load_safety_state() is None:
        return
    from sigforge.layer5_execution.safety import SafetyStateMachine

    sm = SafetyStateMachine(repository)
    sm.apply_to_context(context)
