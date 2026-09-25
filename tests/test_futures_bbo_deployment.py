"""Arrival-BBO deployment package: plan, dry-run, health, refuse-closed."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.bbo_live_collector import SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM
from sigforge.application.bbo_truth import ArrivalBboObservation, ArrivalBboStore
from sigforge.application.futures_bbo_deployment import (
    BBO_CAPTURE_AUTHORIZED,
    REASON_CAPTURE_NOT_AUTHORIZED,
    BboCaptureNotAuthorized,
    deployment_plan,
    dry_run,
    require_capture_authorized,
    run_bounded_capture,
    store_health,
)


def test_plan_reflects_the_open_bounded_capture_gate() -> None:
    assert BBO_CAPTURE_AUTHORIZED is True
    plan = deployment_plan()
    payload = plan.to_payload()
    assert payload["authorized"] is True
    assert payload["requires_api_secret"] is False
    assert payload["arrival_semantics"] == "local_receive_time"
    assert len(payload["symbols"]) == 2
    assert all("fstream.binance.com" in url for url in payload["streams"])
    assert payload["execution_path_capture"] == "BLOCKED_BY_FROZEN_ZONE"


def test_capture_start_is_refused_while_the_gate_is_closed(monkeypatch) -> None:
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", False)
    with pytest.raises(BboCaptureNotAuthorized, match=REASON_CAPTURE_NOT_AUTHORIZED):
        require_capture_authorized()


def test_capture_authorization_can_only_open_with_the_gate(monkeypatch) -> None:
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", True)
    require_capture_authorized()  # does not raise once a Gate opens it


def test_dry_run_connects_to_nothing_and_starts_nothing(tmp_path: Path) -> None:
    report = dry_run(store_path=tmp_path / "missing.db")
    assert report["ok"] is True
    assert report["capture_started"] is False
    assert report["network_connected"] is False
    assert report["blocker"] is None
    assert report["next_gate"] is None


def test_health_report_never_creates_a_missing_store(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.db"
    health = store_health(store_path=missing)
    assert health["status"] == "UNAVAILABLE"
    assert health["observations"] == 0
    assert health["reasons"] == ["BBO_STORE_MISSING"]
    assert missing.exists() is False


def test_health_report_counts_real_observations(tmp_path: Path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(
        ArrivalBboObservation(
            observation_id="obs-1",
            venue="binance_usdm",
            symbol="BTCUSDT",
            observed_at_utc="2026-09-23T00:00:00.900Z",
            received_at_utc="2026-09-23T00:00:01.000Z",
            bid=Decimal("49999"),
            ask=Decimal("50001"),
            source=f"{SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM}@binance_usdm:bookTicker",
            capture_id="capture-1",
        )
    )
    health = store_health(store_path=store.path)
    assert health["status"] == "AVAILABLE"
    assert health["observations"] == 1
    assert health["symbols"]["BTCUSDT"]["count"] == 1
    assert health["symbols"]["ETHUSDT"]["count"] == 0


def test_empty_store_still_reports_unavailable_coverage(tmp_path: Path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    health = store_health(store_path=store.path)
    assert health["observations"] == 0
    assert health["coverage"]["status"] == "UNAVAILABLE"


class _FakeSocket:
    def __init__(self, messages: list[str]) -> None:
        self._messages = messages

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


def test_bounded_runner_refuses_to_start_while_the_gate_is_closed(
    monkeypatch, tmp_path: Path
) -> None:
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", False)
    with pytest.raises(BboCaptureNotAuthorized, match=REASON_CAPTURE_NOT_AUTHORIZED):
        asyncio.run(
            run_bounded_capture(
                symbols=("BTCUSDT",), store_path=tmp_path / "bbo.db", max_seconds=0.1
            )
        )
    assert (tmp_path / "bbo.db").exists() is False


def test_bounded_runner_persists_real_stream_observations(monkeypatch, tmp_path: Path) -> None:
    import sigforge.application.futures_bbo_deployment as module

    monkeypatch.setattr(module, "BBO_CAPTURE_AUTHORIZED", True)
    messages = [
        json.dumps(
            {
                "stream": "btcusdt@bookTicker",
                "data": {
                    "s": "BTCUSDT",
                    "b": "49999",
                    "a": "50001",
                    "u": 1000 + index,
                    "E": 1758585600000 + index,
                },
            }
        )
        for index in range(3)
    ]
    socket = _FakeSocket(messages)
    report = asyncio.run(
        run_bounded_capture(
            symbols=("BTCUSDT",),
            store_path=tmp_path / "bbo.db",
            max_seconds=1.0,
            max_messages=3,
            connector=lambda *a, **k: _FakeConnection(socket),
            receive_clock=lambda: "2026-09-23T00:00:01.000Z",
        )
    )
    assert report["observations"] == 3
    assert report["captures"][0]["source_class"] == "REAL_VENUE_MARKET_STREAM"
    assert report["captures"][0]["valid_observations"] == 3
    health = store_health(store_path=tmp_path / "bbo.db")
    assert health["symbols"]["BTCUSDT"]["count"] == 3
