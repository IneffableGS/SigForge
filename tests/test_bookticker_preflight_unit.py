"""BTCUSDT-only research preflight (no network; checkers injected)."""

from __future__ import annotations

import asyncio

from sigforge.layer1_data.sources.bookticker.disk_watermark import (
    budget_state_from,
    drive_state_from,
)
from sigforge.layer1_data.sources.bookticker.preflight import run_unit_preflight


async def _ws_ok(symbols, seconds):
    return {
        "connected": True,
        "messages": 3,
        "symbols_with_events": list(symbols),
        "missing_symbols": [],
    }


def _drive_safe(path):
    return drive_state_from(used_gb=50.0, free_gb=50.0)


def _budget_safe(path):
    return budget_state_from(used_budget_gb=5.0, budget_gb=22.0)


def test_unit_preflight_passes_btcusdt_only(tmp_path) -> None:
    report = asyncio.run(
        run_unit_preflight(
            tmp_path,
            symbols=["BTCUSDT"],
            budget_gb=22.0,
            ws_checker=_ws_ok,
            drive_checker=_drive_safe,
            budget_checker=_budget_safe,
        )
    )
    assert report["verdict"] == "PASS"
    by_name = {c["name"]: c["status"] for c in report["checks"]}
    assert by_name["SYMBOLS"] == "PASS"
    assert by_name["SYSTEM_DISK_WATERMARK"] == "PASS"
    assert by_name["RESEARCH_BUDGET"] == "PASS"
    assert report["system_disk"]["scope"] == "system_disk"
    assert report["research_budget"]["scope"] == "research_budget"


def test_unit_preflight_rejects_non_btcusdt_symbols(tmp_path) -> None:
    report = asyncio.run(
        run_unit_preflight(
            tmp_path,
            symbols=["BTCUSDT", "ETHUSDT"],
            budget_gb=22.0,
            ws_checker=_ws_ok,
            drive_checker=_drive_safe,
            budget_checker=_budget_safe,
        )
    )
    assert report["verdict"] == "FAIL"
    by_name = {c["name"]: c["status"] for c in report["checks"]}
    assert by_name["SYMBOLS"] == "FAIL"


def test_unit_preflight_fails_on_extra_ws_symbols(tmp_path) -> None:
    async def ws_extra(symbols, seconds):
        return {
            "connected": True,
            "messages": 4,
            "symbols_with_events": ["BTCUSDT", "ETHUSDT"],
            "missing_symbols": [],
        }

    report = asyncio.run(
        run_unit_preflight(
            tmp_path,
            symbols=["BTCUSDT"],
            budget_gb=22.0,
            ws_checker=ws_extra,
            drive_checker=_drive_safe,
            budget_checker=_budget_safe,
        )
    )
    assert report["verdict"] == "FAIL"
    by_name = {c["name"]: c["status"] for c in report["checks"]}
    assert by_name["WS_COVERAGE"] == "FAIL"


def test_unit_preflight_fails_closed_on_drive_pause(tmp_path) -> None:
    def drive_paused(path):
        return drive_state_from(used_gb=95.0, free_gb=5.0)

    report = asyncio.run(
        run_unit_preflight(
            tmp_path,
            symbols=["BTCUSDT"],
            budget_gb=22.0,
            ws_checker=_ws_ok,
            drive_checker=drive_paused,
            budget_checker=_budget_safe,
        )
    )
    assert report["verdict"] == "FAIL"
    by_name = {c["name"]: c["status"] for c in report["checks"]}
    assert by_name["SYSTEM_DISK_WATERMARK"] == "FAIL"


def test_unit_preflight_fails_closed_on_budget_overflow(tmp_path) -> None:
    def budget_full(path):
        return budget_state_from(used_budget_gb=21.0, budget_gb=22.0)

    report = asyncio.run(
        run_unit_preflight(
            tmp_path,
            symbols=["BTCUSDT"],
            budget_gb=22.0,
            ws_checker=_ws_ok,
            drive_checker=_drive_safe,
            budget_checker=budget_full,
        )
    )
    assert report["verdict"] == "FAIL"
    by_name = {c["name"]: c["status"] for c in report["checks"]}
    assert by_name["RESEARCH_BUDGET"] == "FAIL"
