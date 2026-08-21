"""P0: Pilot state machine transitions + append-only persistence."""

from __future__ import annotations

import pytest

from sigforge.pilot.context import PilotPhase
from sigforge.pilot.state import (
    PilotStateError,
    PilotStateMachine,
    PilotStateStore,
)


def test_starts_at_p0():
    sm = PilotStateMachine()
    assert sm.current == PilotPhase.P0_ARCHITECTURE_READY


def test_linear_advance_p0_to_p3():
    sm = PilotStateMachine()
    sm.advance(PilotPhase.P1_PAPER)
    sm.advance(PilotPhase.P2_DEMO)
    sm.advance(PilotPhase.P3_MAINNET_50, approval=True)
    assert sm.current == PilotPhase.P3_MAINNET_50


def test_p2_to_p3_requires_approval():
    sm = PilotStateMachine(initial=PilotPhase.P2_DEMO)
    with pytest.raises(PilotStateError):
        sm.advance(PilotPhase.P3_MAINNET_50)


def test_p3_to_p4_requires_approval_and_p3_completed():
    sm = PilotStateMachine(initial=PilotPhase.P3_MAINNET_50)
    with pytest.raises(PilotStateError):
        sm.advance(PilotPhase.P4_MAINNET_200, approval=True)
    with pytest.raises(PilotStateError):
        sm.advance(
            PilotPhase.P4_MAINNET_200,
            approval=False,
            p3_completed=True,
        )
    sm.advance(PilotPhase.P4_MAINNET_200, approval=True, p3_completed=True)
    assert sm.current == PilotPhase.P4_MAINNET_200


def test_halt_and_stop_terminal():
    sm = PilotStateMachine(initial=PilotPhase.P3_MAINNET_50)
    sm.halt(reason="daily loss")
    assert sm.current == PilotPhase.HALTED
    with pytest.raises(PilotStateError):
        sm.advance(PilotPhase.P4_MAINNET_200)
    sm2 = PilotStateMachine(initial=PilotPhase.P2_DEMO)
    sm2.stop(reason="operator stop")
    assert sm2.current == PilotPhase.STOPPED


def test_history_append_only():
    sm = PilotStateMachine()
    sm.advance(PilotPhase.P1_PAPER)
    sm.advance(PilotPhase.P2_DEMO)
    history = list(sm.history)
    assert len(history) == 2
    assert history[0]["to"] == PilotPhase.P1_PAPER.value
    assert history[1]["to"] == PilotPhase.P2_DEMO.value


def test_state_has_no_real_trading_eligible_field():
    sm = PilotStateMachine()
    assert not hasattr(sm, "real_trading_eligible")
    assert not hasattr(sm, "certified_candidate")
    # snapshot payload must not carry eligibility mutations
    payload = sm.snapshot()
    assert "real_trading_eligible" not in payload
    assert "certified_candidate" not in payload


def test_store_roundtrip_and_append_only(tmp_path):
    store = PilotStateStore(tmp_path / "pilot_state.json")
    sm = PilotStateMachine()
    sm.advance(PilotPhase.P1_PAPER)
    store.save(sm)

    loaded = store.load()
    assert loaded["current"] == PilotPhase.P1_PAPER.value
    assert len(loaded["transitions"]) == 1

    sm2 = PilotStateMachine(initial=PilotPhase(loaded["current"]))
    sm2.advance(PilotPhase.P2_DEMO)
    store.save(sm2)
    loaded2 = store.load()
    assert len(loaded2["transitions"]) == 2
    # history is never truncated
    assert loaded2["transitions"][0]["to"] == PilotPhase.P1_PAPER.value
    assert loaded2["transitions"][1]["to"] == PilotPhase.P2_DEMO.value

