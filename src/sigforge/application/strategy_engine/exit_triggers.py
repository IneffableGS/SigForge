"""G2-hardening: lifecycle bridge + manager-driven exit triggers.

Protector/SafetyFlatten remain execution triggers; this bridge records their
protection-executed exits in PositionManager and the evaluator drives
manager-owned exits (time-stop, protection-loss). Safety/emergency keeps the
highest veto and is recorded, never duplicated as a second lifecycle owner.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionState,
)


_TRIGGER_MAP: dict[str, ExitReason] = {
    "stop_loss": ExitReason.STOP_LOSS,
    "take_profit": ExitReason.TAKE_PROFIT,
    "trailing_stop": ExitReason.TRAILING_STOP,
    "emergency_flatten": ExitReason.EMERGENCY_FLATTEN,
    "liquidation_protection": ExitReason.LIQUIDATION_PROTECTION,
}


class LifecycleBridge:
    """Adapts executor notifications (position_id|symbol, trigger) to request_exit."""

    def __init__(self, controller: ExitController) -> None:
        self._controller = controller

    @property
    def notify(self) -> Callable[[str, str, bool], None]:
        return self._notify

    def _notify(self, key: str, trigger: str, protection_executed: bool) -> None:
        reason = _TRIGGER_MAP.get(trigger)
        if reason is None:
            return
        manager = self._controller.manager
        ids = [key] if manager.get(key) is not None else [
            pid for pid in manager.position_ids()
            if manager.get(pid).symbol == key
        ]
        for pid in ids:
            self._controller.handle_exit_trigger(
                position_id=pid,
                trigger=reason,
                protection_executed=protection_executed,
            )


class ExitTriggerEvaluator:
    """Manager-owned exit triggers: time-stop and protection-loss."""

    def __init__(
        self,
        controller: ExitController,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._controller = controller
        self._now = now_provider or (lambda: datetime.now(timezone.utc))

    def run_exit_checks(self) -> dict:
        results: dict = {"time_stops": [], "protection_losses": []}
        manager = self._controller.manager
        for pid in manager.position_ids():
            pos = manager.get(pid)
            if pos.state == PositionState.ENTRY_PENDING and not pos.protection_registered:
                results["protection_losses"].append(pid)
                continue
            if pos.state != PositionState.OPEN or pos.opened_at is None:
                continue
            deadline = None
            trigger = ExitReason.TIME_STOP
            if pos.max_holding_seconds is not None:
                deadline = pos.opened_at + timedelta(
                    seconds=int(pos.max_holding_seconds)
                )
                trigger = ExitReason.MAX_HOLDING
            elif pos.expected_horizon is not None:
                deadline = pos.opened_at + timedelta(
                    seconds=int(pos.expected_horizon) * 3600
                )
            if deadline is not None:
                if self._now() >= deadline:
                    out = self._controller.handle_exit_trigger(
                        position_id=pid,
                        trigger=trigger,
                    )
                    results["time_stops"].append((pid, out.action))
        return results
