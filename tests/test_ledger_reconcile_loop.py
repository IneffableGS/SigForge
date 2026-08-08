"""Production Hardening P1-1: periodic ledger reconciliation loop."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import pytest

from sigforge.application import trading_runtime
from sigforge.application.trading_runtime import (
    run_periodic_ledger_reconciliation,
    should_run_ledger_reconciliation,
)


def _sf(*, profile_role: str = "trading", ledger_v0: bool = True, ledger=True):
    return SimpleNamespace(
        settings=SimpleNamespace(
            profile_role=profile_role,
            execution=SimpleNamespace(
                submission_ledger_v0=ledger_v0,
                ledger_reconcile_interval_sec=300,
            ),
        ),
        pipeline=SimpleNamespace(submission_ledger=object() if ledger else None),
    )


def test_should_run_for_trading_profile_with_ledger() -> None:
    assert should_run_ledger_reconciliation(_sf()) is True


def test_skipped_for_analysis_profile() -> None:
    assert should_run_ledger_reconciliation(_sf(profile_role="analysis")) is False


def test_skipped_when_ledger_flag_off() -> None:
    assert should_run_ledger_reconciliation(_sf(ledger_v0=False)) is False


def test_skipped_when_ledger_not_wired() -> None:
    assert should_run_ledger_reconciliation(_sf(ledger=False)) is False


def test_loop_calls_recovery_periodically_and_survives_errors(
    monkeypatch,
    caplog,
) -> None:
    caplog.set_level(logging.INFO)
    calls: list[int] = []

    def fake_recovery(sf, **kwargs):
        calls.append(len(calls))
        if len(calls) == 1:
            raise RuntimeError("venue unavailable")
        return [{"intent_id": "x", "resolved_state": "submitted"}]

    monkeypatch.setattr(trading_runtime, "run_ledger_recovery", fake_recovery)

    iterations = 0

    async def fake_sleep(_):
        nonlocal iterations
        iterations += 1
        if iterations >= 3:
            raise asyncio.CancelledError

    async def run() -> None:
        await run_periodic_ledger_reconciliation(
            _sf(),
            interval_sec=30,
            sleep=fake_sleep,
        )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())

    assert iterations == 3
    assert len(calls) == 2
    assert "tick failed" in caplog.text
    assert "processed 1 entries" in caplog.text


def test_interval_is_clamped_to_minimum(monkeypatch) -> None:
    captured: dict[str, int] = {}

    async def fake_sleep(seconds):
        captured["seconds"] = seconds
        raise asyncio.CancelledError

    async def run() -> None:
        await run_periodic_ledger_reconciliation(
            _sf(),
            interval_sec=1,
            sleep=fake_sleep,
        )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())
    assert captured["seconds"] == 10
