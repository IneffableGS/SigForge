"""Preflight tooling for the 7-day spike (root safety, disk, symbols, WS)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

import sigforge.layer1_data.sources.bookticker.preflight as preflight_mod
from sigforge.layer1_data.sources.bookticker.preflight import (
    collector_is_keyless,
    disk_free_gb,
    exchange_symbols,
    root_conflicts,
    run_preflight,
    symbols_match_runbook,
    websockets_version_ok,
)
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
    utc_day_of,
)


def test_disk_free_gb(monkeypatch) -> None:
    class _Usage:
        total = 0
        used = 0
        free = 40 * 1024 ** 3

    monkeypatch.setattr(
        preflight_mod.shutil,
        "disk_usage",
        lambda path: _Usage(),
    )
    assert disk_free_gb("X:/any") == 40.0


def test_root_conflicts_empty_dir_passes(tmp_path) -> None:
    assert root_conflicts(tmp_path) == []


def test_root_conflicts_detect_sealed_manifest(tmp_path) -> None:
    (tmp_path / "manifests").mkdir(parents=True)
    (tmp_path / "manifests" / "2026-08-21.json").write_text("{}", encoding="utf-8")
    assert any("sealed manifest" in r for r in root_conflicts(tmp_path))


def test_root_conflicts_detect_today_files(tmp_path) -> None:
    today = utc_day_of(1787325893916)
    raw = raw_jsonl_path(tmp_path, today, "BTCUSDT")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("{}", encoding="utf-8")
    assert any("today raw/csv" in r for r in root_conflicts(tmp_path, now_ms=1787325893916))


def test_root_conflicts_detect_prior_audit_artifacts(tmp_path) -> None:
    (tmp_path / "snapshot").mkdir(parents=True)
    (tmp_path / "snapshot" / "manifest.json").write_text("{}", encoding="utf-8")
    assert any("prior audit" in r for r in root_conflicts(tmp_path))


def test_exchange_symbols_matches_runbook() -> None:
    expected = (
        "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
        "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
        "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
        "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
    )
    assert len(exchange_symbols()) == 19
    assert tuple(exchange_symbols()) == expected
    assert symbols_match_runbook() is True


def test_websockets_version_ok() -> None:
    ok, version = websockets_version_ok()
    assert ok is True
    assert version


def test_collector_is_keyless() -> None:
    assert collector_is_keyless() is True


async def test_run_preflight_verdict_pass(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(preflight_mod, "disk_free_gb", lambda path: 40.0)

    async def fake_ws_checker(symbols, seconds):
        return {"connected": True, "symbols_with_events": list(symbols), "messages": 99}

    report = await run_preflight(
        root=tmp_path,
        ws_seconds=1,
        ws_checker=fake_ws_checker,
    )
    assert report["verdict"] == "PASS"
    assert report["disk_free_gb"] == 40.0
    assert report["symbol_count"] == 19
    assert report["ws"]["symbols_with_events"] == exchange_symbols()


async def test_run_preflight_verdict_fail_on_conflict(tmp_path, monkeypatch) -> None:
    (tmp_path / "manifests").mkdir(parents=True)
    (tmp_path / "manifests" / "2026-08-21.json").write_text("{}", encoding="utf-8")

    async def fake_ws_checker(symbols, seconds):
        return {"connected": True, "symbols_with_events": [], "messages": 0}

    report = await run_preflight(
        root=tmp_path,
        ws_seconds=1,
        ws_checker=fake_ws_checker,
    )
    assert report["verdict"] == "FAIL"
    assert any("WORM" in c["name"] for c in report["checks"] if c["status"] == "FAIL")
