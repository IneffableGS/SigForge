from __future__ import annotations

import json
import pytest
from pathlib import Path


def test_open_and_list(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    evt = log.open_event("truth", "Fill reconciliation mismatch on BTC/USDT")
    assert evt.event_type == "open"
    assert evt.category == "truth"
    assert len(evt.event_id) > 0

    events = log.load()
    assert len(events) == 1
    assert events[0].description == "Fill reconciliation mismatch on BTC/USDT"


def test_resolve_clears_open(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    opened = log.open_event("risk", "DailyLoss did not trigger at threshold")
    assert len(log.open_incidents()) == 1

    log.resolve_event(opened.event_id, "Confirmed config error, fixed threshold")
    assert len(log.open_incidents()) == 0


def test_summary_clear_when_all_resolved(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    e1 = log.open_event("ops", "Heartbeat timeout")
    e2 = log.open_event("truth", "Position mismatch")
    log.resolve_event(e1.event_id, "Heartbeat restored")
    log.resolve_event(e2.event_id, "Position synced")

    s = log.summary()
    assert s["observation_window_clear"] is True
    assert s["open"] == 0
    assert s["resolved"] == 2


def test_summary_not_clear_with_open(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    log.open_event("risk", "Stop loss not triggered")

    s = log.summary()
    assert s["observation_window_clear"] is False
    assert s["open"] == 1


def test_to_dict_serializable(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    evt = log.open_event("other", "Test event")
    d = evt.to_dict()
    # Must be JSON-serializable
    serialized = json.dumps(d)
    assert "event_id" in serialized
    assert "open" in serialized


def test_empty_log_summary(tmp_path):
    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(tmp_path / "obs.jsonl")
    s = log.summary()
    assert s["total"] == 0
    assert s["observation_window_clear"] is True
