"""Continuous bounded BBO capture covering the whole round-trip (capability D).

The failure being fixed: one finite pre-execution capture was awaited *before* the exit
leg was submitted, so the exit fill could only be bound if it landed within the 1000 ms
staleness budget of the capture's last observation (in Attempt #1 the closing fill was
31.468 s later -> EXIT BBO BINDING IMPOSSIBLE).

The fix keeps the BBO contract untouched (authority clock = local_receive_time, staleness
= 1000 ms) and only changes the session lifecycle: the same bounded session now covers
ENTRY and EXIT and is stopped by an explicit signal once the exit fill is bound.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.bbo_live_collector import (
    MAX_STALENESS_MS,
    CaptureReport,
    bbo_live_status,
)
from sigforge.application.benchmark_truth import BENCHMARK_MAX_AGE_MS
from sigforge.application.futures_bbo_deployment import BBO_POLICY, run_bounded_capture


class _FakeSocket:
    def __init__(self, messages: list[str]) -> None:
        self._messages = list(messages)

    async def recv(self) -> str:
        if not self._messages:
            await asyncio.sleep(0.05)
            raise asyncio.TimeoutError
        return self._messages.pop(0)


class _FakeConnection:
    def __init__(self, socket: _FakeSocket) -> None:
        self._socket = socket

    async def __aenter__(self) -> _FakeSocket:
        return self._socket

    async def __aexit__(self, *exc: object) -> bool:
        return False


def _messages(count: int) -> list[str]:
    return [
        json.dumps(
            {
                "stream": "solusdt@bookTicker",
                "data": {
                    "s": "SOLUSDT",
                    "b": "120.5500",
                    "a": "120.5600",
                    "u": 1000 + index,
                    "E": 1790349086000 + index,
                },
            }
        )
        for index in range(count)
    ]


def test_bbo_contract_is_unchanged(monkeypatch):
    """D1: freshness (1000 ms) and the authority clock (local receive) must not move."""
    assert MAX_STALENESS_MS == BENCHMARK_MAX_AGE_MS == 1000
    status = bbo_live_status()
    assert status["arrival_semantics"] == "local_receive_time"
    assert status["max_staleness_ms"] == 1000
    assert BBO_POLICY["authority_clock"] == "local_receive_time"
    assert BBO_POLICY["required_legs"] == ("entry", "exit")
    assert "1000" in BBO_POLICY["missing_or_stale_rule"] or "UNKNOWN" in (
        BBO_POLICY["missing_or_stale_rule"]
    )
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", True)
    assert module.require_capture_authorized() is None


def test_capture_report_carries_the_stop_signal_diagnostic():
    report = CaptureReport(capture_id="c", symbol="SOLUSDT", venue="binance_usdm", stream="bookTicker")
    assert report.stopped_by_signal is False
    assert report.to_payload()["stopped_by_signal"] is False


def test_bounded_capture_stops_on_the_signal_before_the_deadline(monkeypatch, tmp_path: Path):
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", True)
    socket = _FakeSocket(_messages(3))
    stop_event = asyncio.Event()

    async def _driver():
        task = asyncio.create_task(
            run_bounded_capture(
                symbols=("SOLUSDT",),
                store_path=tmp_path / "bbo.db",
                max_seconds=30.0,
                connector=lambda *a, **k: _FakeConnection(socket),
                receive_clock=lambda: "2026-09-25T15:11:26.000Z",
                stop_event=stop_event,
            )
        )
        await asyncio.sleep(0.2)  # let the session ingest a few messages
        stop_event.set()
        return await asyncio.wait_for(task, timeout=5.0)

    report = asyncio.run(_driver())
    capture = report["captures"][0]
    assert capture["stopped_by_signal"] is True
    assert capture["source_class"] == "REAL_VENUE_MARKET_STREAM"
    assert capture["valid_observations"] > 0
    assert report["observations"] > 0


def test_bounded_capture_without_a_signal_still_ends_at_the_deadline(monkeypatch, tmp_path: Path):
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", True)
    report = asyncio.run(
        run_bounded_capture(
            symbols=("SOLUSDT",),
            store_path=tmp_path / "bbo.db",
            max_seconds=0.3,
            max_messages=2,
            connector=lambda *a, **k: _FakeConnection(_FakeSocket(_messages(2))),
            receive_clock=lambda: "2026-09-25T15:11:26.000Z",
        )
    )
    assert report["captures"][0]["stopped_by_signal"] is False
    assert report["captures"][0]["valid_observations"] == 2
