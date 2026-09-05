"""Preflight checks for starting the 7-day bookTicker spike.

Runs before the formal collection on the designated root (e.g.
``S:/sigforge/l1_spike``): disk space, WORM-root safety, 19-symbol
consistency with the runbook, websockets version, keyless collector, and a
short live WS coverage test (in-memory only, writes nothing).
"""

from __future__ import annotations

import asyncio
import inspect
import json
import shutil
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import websockets

from sigforge.layer1_data.sources.bookticker.collector import (
    build_stream_url,
    run_collector,
)
from sigforge.layer1_data.sources.bookticker import disk_watermark
from sigforge.layer1_data.sources.bookticker.worm import utc_day_of
from sigforge.layer7_evolution.research.wave2a import PANEL_SYMBOLS

MIN_DISK_FREE_GB = 30.0
MIN_WEBSOCKETS = (12, 0)
RUNBOOK_EXCHANGE_SYMBOLS: tuple[str, ...] = (
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
)


def disk_free_gb(path: str | Path) -> float:
    return shutil.disk_usage(str(path)).free / (1024 ** 3)


def root_conflicts(root: str | Path, now_ms: int | None = None) -> list[str]:
    """Return WORM/audit conflicts that would poison a fresh formal run."""
    root = Path(root)
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    today = utc_day_of(now_ms).strftime("%Y-%m-%d")
    problems: list[str] = []
    manifests = list((root / "manifests").glob("*.json")) if (root / "manifests").exists() else []
    if manifests:
        problems.append(f"sealed manifest present: {manifests[0]}")
    today_raw = list((root / "raw" / today).glob("*.jsonl.gz")) if (root / "raw" / today).exists() else []
    if today_raw:
        problems.append(f"today raw/csv present: {today_raw[0]}")
    today_csv = (
        list((root / "binance-futures" / "book_ticker").glob(f"*/*-{today}.csv.gz"))
        if (root / "binance-futures" / "book_ticker").exists()
        else []
    )
    if today_csv:
        problems.append(f"today raw/csv present: {today_csv[0]}")
    if (root / "spike.db").exists():
        problems.append("prior audit store present: spike.db")
    if (root / "snapshot" / "manifest.json").exists():
        problems.append("prior audit snapshot present: snapshot/manifest.json")
    return problems


def exchange_symbols() -> list[str]:
    return [s.replace("/", "") for s in PANEL_SYMBOLS]


def symbols_match_runbook() -> bool:
    return tuple(exchange_symbols()) == RUNBOOK_EXCHANGE_SYMBOLS


def websockets_version_ok(min_version: tuple[int, int] = MIN_WEBSOCKETS) -> tuple[bool, str]:
    raw = getattr(websockets, "__version__", "0")
    parts = tuple(int(p) for p in raw.split(".")[:2])
    return (parts >= min_version, raw)


def collector_is_keyless() -> bool:
    params = inspect.signature(run_collector).parameters
    forbidden = {"api_key", "api_secret", "secret", "credential", "key"}
    return not (forbidden & set(params))


async def ws_symbol_coverage(symbols: list[str], seconds: float) -> dict[str, Any]:
    """In-memory coverage probe: does every symbol receive bookTicker events?"""
    url = build_stream_url(symbols)
    counts: dict[str, int] = {}
    messages = 0
    connected = False
    start = time.monotonic()
    try:
        async with websockets.connect(url, ping_interval=20, max_size=2 ** 22) as ws:
            connected = True
            while time.monotonic() - start < seconds:
                raw = await asyncio.wait_for(ws.recv(), timeout=min(10.0, seconds))
                payload = json.loads(raw)
                sym = payload.get("data", {}).get("s", "?")
                counts[sym] = counts.get(sym, 0) + 1
                messages += 1
    except Exception:
        pass
    with_events = sorted(counts)
    missing = sorted(set(symbols) - set(with_events))
    return {
        "connected": connected,
        "messages": messages,
        "symbols_with_events": with_events,
        "missing_symbols": missing,
    }


async def run_preflight(
    root: str | Path,
    *,
    ws_seconds: float = 15.0,
    ws_checker: Callable[[list[str], float], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run all preflight checks; verdict PASS only when every check passes."""
    root = Path(root)
    ws_checker = ws_checker or ws_symbol_coverage
    free_gb = disk_free_gb(root)
    conflicts = root_conflicts(root)
    symbols = exchange_symbols()
    ws_ok, ws_version = websockets_version_ok()
    ws_report = await ws_checker(symbols, ws_seconds)

    checks: list[dict[str, Any]] = [
        {
            "name": "DISK_SPACE",
            "status": "PASS" if free_gb >= MIN_DISK_FREE_GB else "FAIL",
            "detail": f"{free_gb:.1f} GB free (need >= {MIN_DISK_FREE_GB:.0f} GB)",
        },
        {
            "name": "ROOT_WORM_SAFETY",
            "status": "PASS" if not conflicts else "FAIL",
            "detail": "no conflicts" if not conflicts else "; ".join(conflicts),
        },
        {
            "name": "SYMBOLS",
            "status": "PASS" if len(symbols) == 19 and symbols_match_runbook() else "FAIL",
            "detail": f"{len(symbols)} symbols, runbook match={symbols_match_runbook()}",
        },
        {
            "name": "WEBSOCKETS_VERSION",
            "status": "PASS" if ws_ok else "FAIL",
            "detail": f"websockets {ws_version} (need >= {MIN_WEBSOCKETS[0]}.{MIN_WEBSOCKETS[1]})",
        },
        {
            "name": "KEYLESS_COLLECTOR",
            "status": "PASS" if collector_is_keyless() else "FAIL",
            "detail": "collector has no credential parameter",
        },
        {
            "name": "WS_COVERAGE",
            "status": (
                "PASS"
                if ws_report.get("connected") and not ws_report.get("missing_symbols")
                else "FAIL"
            ),
            "detail": (
                f"connected={ws_report.get('connected')}, messages={ws_report.get('messages')}, "
                f"missing={ws_report.get('missing_symbols')}"
            ),
        },
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    return {
        "protocol_version": "spike-preflight-v1",
        "verdict": verdict,
        "root": str(root),
        "disk_free_gb": round(free_gb, 2),
        "symbol_count": len(symbols),
        "checks": checks,
        "ws": ws_report,
        "certification_state": {
            "certification_window": "2023-06-01..2024-03-29 (R2 window redefinition, 2026-08-22)",
            "spike_snapshot_will_be": "engineering-only (include_research_datasets=False)",
            "promotion_live_side_effects": "none",
        },
    }


async def run_unit_preflight(
    root: str | Path,
    *,
    symbols: list[str],
    budget_gb: float = 22.0,
    ws_seconds: float = 15.0,
    ws_checker: Callable[[list[str], float], Awaitable[dict[str, Any]]] | None = None,
    drive_checker: Callable[[str | Path], dict[str, Any]] | None = None,
    budget_checker: Callable[[str | Path], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """BTCUSDT-only research preflight (unit scope).

    - probes ONLY the provided symbols over WS (default: BTCUSDT);
    - system disk watermark and research budget are separate checks;
    - ``budget_gb`` is the research storage budget (not disk capacity);
    - legacy 19-symbol ``run_preflight`` is untouched.
    """
    root = Path(root)
    ws_checker = ws_checker or ws_symbol_coverage
    drive = drive_checker(root) if drive_checker else disk_watermark.drive_state(root)
    budget = (
        budget_checker(root)
        if budget_checker
        else disk_watermark.budget_state_from(
            disk_watermark.research_budget_bytes_gb(root), budget_gb
        )
    )
    conflicts = root_conflicts(root)
    ws_ok, ws_version = websockets_version_ok()
    ws_report = await ws_checker(symbols, ws_seconds)
    seen = set(ws_report.get("symbols_with_events", []))
    expected = set(symbols)
    extra = sorted(seen - expected)
    checks: list[dict[str, Any]] = [
        {
            "name": "ROOT_WORM_SAFETY",
            "status": "PASS" if not conflicts else "FAIL",
            "detail": "no conflicts" if not conflicts else "; ".join(conflicts),
        },
        {
            "name": "SYMBOLS",
            "status": (
                "PASS"
                if len(set(symbols)) == 1 and set(symbols) == {"BTCUSDT"}
                else "FAIL"
            ),
            "detail": f"symbols={sorted(set(symbols))}",
        },
        {
            "name": "SYSTEM_DISK_WATERMARK",
            "status": (
                "PASS"
                if drive.get("write_allowed") is True
                else "FAIL"
            ),
            "detail": (
                f"state={drive.get('state')} "
                f"fraction={drive.get('fraction')} "
                f"(scope={drive.get('scope')})"
            ),
        },
        {
            "name": "RESEARCH_BUDGET",
            "status": (
                "PASS"
                if budget.get("write_allowed") is True
                else "FAIL"
            ),
            "detail": (
                f"state={budget.get('state')} "
                f"fraction={budget.get('fraction')} "
                f"budget_gb={budget_gb} (scope={budget.get('scope')})"
            ),
        },
        {
            "name": "WEBSOCKETS_VERSION",
            "status": "PASS" if ws_ok else "FAIL",
            "detail": f"websockets {ws_version}",
        },
        {
            "name": "KEYLESS_COLLECTOR",
            "status": "PASS" if collector_is_keyless() else "FAIL",
            "detail": "collector has no credential parameter",
        },
        {
            "name": "WS_COVERAGE",
            "status": (
                "PASS"
                if ws_report.get("connected")
                and not ws_report.get("missing_symbols")
                and not extra
                else "FAIL"
            ),
            "detail": (
                f"connected={ws_report.get('connected')}, "
                f"messages={ws_report.get('messages')}, "
                f"missing={ws_report.get('missing_symbols')}, "
                f"extra_symbols={extra}"
            ),
        },
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    return {
        "protocol_version": "research-unit-preflight-v1",
        "verdict": verdict,
        "root": str(root),
        "symbols": sorted(set(symbols)),
        "budget_gb": budget_gb,
        "system_disk": drive,
        "research_budget": budget,
        "checks": checks,
        "ws": ws_report,
        "certification_state": {
            "certification_window": "current-validation-only (unit scope)",
            "promotion_live_side_effects": "none",
        },
    }
