"""P0 Emergency Gate — thin latch module (Task C1).

Reuses existing kill_switch / TradingState.HALTED on TradingContext.
Never auto-clears; requires explicit human call to clear_emergency().
Flag: execution.emergency_gate_v0 (default OFF).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EmergencyState:
    active: bool
    reason: str = ""
    promotion_locked: bool = False


def activate_emergency(context, reason: str) -> EmergencyState:
    """Latch kill_switch=True, trading_state=HALTED, promotion_locked=True.

    ``context`` is a TradingContext (or any object with the three fields).
    Returns the resulting EmergencyState.
    """
    from sigforge.contracts.trading_state import TradingState

    context.kill_switch = True
    context.trading_state = TradingState.HALTED
    context.promotion_locked = True
    return EmergencyState(active=True, reason=reason, promotion_locked=True)


def clear_emergency(context) -> EmergencyState:
    """Explicit human-only clear.  Never call this automatically.

    Clears kill_switch and trading_state; promotion_locked stays True
    until the operator confirms via Runbook checklist.
    Returns EmergencyState(active=False).
    """
    from sigforge.contracts.trading_state import TradingState

    context.kill_switch = False
    context.trading_state = TradingState.NORMAL
    # promotion_locked intentionally NOT cleared here — ops must confirm.
    return EmergencyState(active=False, reason="", promotion_locked=context.promotion_locked)


def is_emergency_active(context) -> bool:
    """True when kill_switch is latched on the context."""
    return bool(getattr(context, "kill_switch", False))
