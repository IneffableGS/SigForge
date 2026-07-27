from __future__ import annotations

import pytest

from sigforge.layer5_execution.protector_escalation import (
    ProtectorFailure,
    escalate_protector_failures,
)


class RecordingKill:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


class RecordingFlatten:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


class RaisingKill:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        raise RuntimeError("kill switch unavailable")


def test_empty_no_safety_call():
    kill, flat = RecordingKill(), RecordingFlatten()
    result = escalate_protector_failures([], kill_switch=kill, emergency_flatten=flat)
    assert result.actions == []
    assert kill.calls == []
    assert flat.calls == []


def test_orphan_maps_to_halt_only():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert flat.calls == []
    assert result.actions[0].safety_action == "kill"
    assert result.actions[0].ok is True


def test_liquidation_maps_to_kill_plus_flatten():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="force_reduce_failed")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert kill.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert flat.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert result.actions[0].safety_action == "kill+flatten"


def test_mixed_list_maps_each():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [
        ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl"),
        ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="force_reduce_failed"),
    ]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert len(result.actions) == 2
    assert kill.calls == [
        ("orphan_protection:p1", "auto:protector"),
        ("liquidation_unrecoverable:p2", "auto:protector_unrecoverable"),
    ]
    assert flat.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]


def test_flatten_absent_orphan_still_halts():
    kill = RecordingKill()
    fails = [ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=None)
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert result.actions[0].safety_action == "kill"


def test_liquidation_without_flatten_degrades_to_kill():
    kill = RecordingKill()
    fails = [ProtectorFailure(position_id="p2", kind="liquidation_unrecoverable", reason="x")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=None)
    assert kill.calls == [("liquidation_unrecoverable:p2", "auto:protector_unrecoverable")]
    assert result.actions[0].safety_action == "kill"


def test_unknown_kind_raises():
    kill, flat = RecordingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p9", kind="bogus", reason="x")]
    with pytest.raises(ValueError):
        escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)


def test_ok_false_when_kill_raises():
    kill, flat = RaisingKill(), RecordingFlatten()
    fails = [ProtectorFailure(position_id="p1", kind="orphan_protection", reason="orphan_sl")]
    result = escalate_protector_failures(fails, kill_switch=kill, emergency_flatten=flat)
    assert kill.calls == [("orphan_protection:p1", "auto:protector")]
    assert flat.calls == []
    assert result.actions[0].ok is False
    assert result.actions[0].safety_action == "kill"
