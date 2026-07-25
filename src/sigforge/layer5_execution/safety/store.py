"""Persist SafetySnapshot via Repository.app_state (Truth-style)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from sigforge.layer5_execution.safety.state import SafetySnapshot, SafetyState

if TYPE_CHECKING:
    from sigforge.persistence.repository import Repository

SAFETY_STATE_KEY = "safety_state"


def save_safety_snapshot(repository: Repository, snapshot: SafetySnapshot) -> None:
    repository.save_safety_state(snapshot.to_dict())


def load_safety_snapshot(repository: Repository) -> SafetySnapshot | None:
    raw = repository.load_safety_state()
    if raw is None:
        return None
    return SafetySnapshot.from_dict(raw)


def hydrate_snapshot_for_runtime(snapshot: SafetySnapshot) -> SafetySnapshot:
    """Fail-closed restart policy (SCAS §7 / Phase 2B plan).

    Incomplete REDUCING → HALTED + kill latched. Keep ``flatten_active`` so
    single-flight rejects concurrent campaigns; Ops may retry flatten which
    clears the interrupted lock under confirm.
    Never auto-resume to NORMAL.
    """
    if snapshot.state == SafetyState.REDUCING or snapshot.flatten_active:
        was_reducing = snapshot.state == SafetyState.REDUCING
        snapshot.state = SafetyState.HALTED
        snapshot.kill_switch = True
        snapshot.fail_closed_on_load = True
        snapshot.promotion_locked = True
        # Preserve lock if mid-campaign / interrupted reducing.
        if was_reducing:
            snapshot.flatten_active = True
        if not snapshot.last_reason:
            snapshot.last_reason = "restart_while_reducing"
        if not snapshot.last_source:
            snapshot.last_source = "safety_hydrate"
    elif snapshot.state in (
        SafetyState.HALTED,
        SafetyState.RECOVERY,
        SafetyState.EMERGENCY,
    ):
        snapshot.kill_switch = True
    return snapshot
