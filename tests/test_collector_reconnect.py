"""RG-05 Collector reliability: reconnect budget resets on successful connection.

Root cause: ``reconnect_attempt`` monotonically increased across the
collector's entire lifetime. After MAX_RECONNECT_ATTEMPTS (5) cumulative
failures, the collector crashed permanently — even if the failures were
days apart and separated by long successful periods.

Fix: reset ``reconnect_attempt = 0`` after successfully entering a new
WebSocket connection, so the budget applies to *consecutive* failures only.
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock

import pytest

import sigforge.layer1_data.sources.bookticker.collector as collector_module
from sigforge.layer1_data.sources.bookticker.collector import (
    MAX_RECONNECT_ATTEMPTS,
    run_collector,
)

_MSG = json.dumps({
    "stream": "solusdt@bookTicker",
    "data": {
        "u": 42, "s": "SOLUSDT",
        "b": "100.0", "B": "1.0",
        "a": "100.1", "A": "1.0",
        "T": 1700000000000, "E": 1700000000000,
    },
})


class _FakeWs:
    """Fake WebSocket: fails on enter if should_fail, else sends messages."""

    def __init__(self, should_fail: bool, msg_count: int = 3):
        self._should_fail = should_fail
        self._msg_target = msg_count
        self._msg_sent = 0

    async def __aenter__(self):
        if self._should_fail:
            raise ConnectionResetError("simulated connection failure")
        return self

    async def __aexit__(self, *args):
        return None

    async def recv(self):
        if self._msg_sent >= self._msg_target:
            raise ConnectionResetError("simulated post-message drop")
        self._msg_sent += 1
        return _MSG


def _make_sequence_factory(sequence: list[bool], stop_event: asyncio.Event | None = None):
    """Factory that follows the given fail/success sequence.

    With ``stop_event`` the collector is asked to stop once the last scripted
    connection is handed out, so the run ends by the sequence, not by wall time."""
    calls = {"n": 0}

    def factory():
        idx = calls["n"]
        calls["n"] += 1
        if stop_event is not None and idx == len(sequence) - 1:
            stop_event.set()
        should_fail = sequence[idx] if idx < len(sequence) else True
        return _FakeWs(should_fail=should_fail, msg_count=3 if not should_fail else 0)

    return factory


@pytest.fixture(autouse=True)
def _no_backoff_wait(monkeypatch):
    # The tests count reconnect attempts; the real exponential backoff only made them
    # wait ~40 s each.
    monkeypatch.setattr(collector_module, "backoff_seconds", lambda attempt: 0.0)


@pytest.mark.asyncio
async def test_collector_survives_intermittent_failures(tmp_path):
    """3 failures → success → 4 failures = 7 total failures.
    
    Without fix: crash at reconnect_attempt 6 (> 5).
    With fix: counter resets after success → only 4 consecutive → survives.
    """
    # Sequence: F F F S F F F F  (3 fail, 1 success, 4 fail)
    seq = [False, False, False, True, False, False, False, False]
    stop = asyncio.Event()
    factory = _make_sequence_factory(seq, stop)

    result = await run_collector(
        symbols=["SOLUSDT"],
        root=str(tmp_path),
        max_seconds=30.0,
        ws_factory=factory,
        recv_timeout_s=1.0,
        stop_event=stop,
    )
    # If we get here, the collector survived (did NOT crash at 5 cumulative)
    assert result is not None
    assert result["messages_seen"] > 0


@pytest.mark.asyncio
async def test_collector_still_crashes_on_consecutive_failures(tmp_path):
    """MAX_RECONNECT_ATTEMPTS consecutive failures still crash (unchanged)."""
    seq = [False] * (MAX_RECONNECT_ATTEMPTS + 2)  # 7 consecutive failures
    factory = _make_sequence_factory(seq)

    with pytest.raises(RuntimeError, match="reconnect failed"):
        await run_collector(
            symbols=["SOLUSDT"],
            root=str(tmp_path),
            max_seconds=60.0,
            ws_factory=factory,
            recv_timeout_s=1.0,
        )
