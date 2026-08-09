"""Sprint 3B Commit 2: first-order operational readiness checklist (read-only)."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer7_evolution.alpha.operational_readiness import (
    build_operational_readiness,
)


def _settings(**overrides) -> SimpleNamespace:
    base = dict(
        force_open=False,
        auto_confirm_modes=[],
        soft_block_modes=["testnet", "live"],
        push_channel="feishu_app",
        profile_role="trading",
    )
    base.update(overrides)
    return SimpleNamespace(
        alpha=SimpleNamespace(
            ops_gate=SimpleNamespace(
                force_open=base["force_open"],
                soft_block_modes=base["soft_block_modes"],
            )
        ),
        execution=SimpleNamespace(auto_confirm_modes=base["auto_confirm_modes"]),
        alerts=SimpleNamespace(push_channel=base["push_channel"]),
        profile_role=base["profile_role"],
    )


def _fresh_heartbeat(tmp_path: Path) -> Path:
    p = tmp_path / "health" / "sigforge_heartbeat.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}", encoding="utf-8")
    return p


def test_all_ok_readiness(tmp_path) -> None:
    hb = _fresh_heartbeat(tmp_path)
    report = build_operational_readiness(
        _settings(), heartbeat_path=hb, heartbeat_max_age_sec=180
    )
    assert report.ok is True
    names = {i.name for i in report.items}
    assert {
        "force_open_disabled",
        "auto_confirm_empty",
        "live_soft_blocked",
        "heartbeat_fresh",
        "alert_channel_configured",
        "trading_profile",
    } <= names


def test_flag_failures_are_listed(tmp_path) -> None:
    hb = _fresh_heartbeat(tmp_path)
    report = build_operational_readiness(
        _settings(
            force_open=True,
            auto_confirm_modes=["paper"],
            soft_block_modes=["testnet"],
            push_channel="none",
            profile_role="analysis",
        ),
        heartbeat_path=hb,
    )
    assert report.ok is False
    by_name = {i.name: i for i in report.items}
    assert by_name["force_open_disabled"].ok is False
    assert by_name["auto_confirm_empty"].ok is False
    assert by_name["live_soft_blocked"].ok is False
    assert by_name["alert_channel_configured"].ok is False
    assert by_name["trading_profile"].ok is False


def test_stale_or_missing_heartbeat_fails(tmp_path) -> None:
    stale = _fresh_heartbeat(tmp_path)
    old = time.time() - 3600
    os.utime(stale, (old, old))
    report = build_operational_readiness(
        _settings(), heartbeat_path=stale, heartbeat_max_age_sec=180
    )
    assert report.ok is False
    by_name = {i.name: i for i in report.items}
    assert by_name["heartbeat_fresh"].ok is False

    missing = build_operational_readiness(
        _settings(), heartbeat_path=tmp_path / "nope.json", heartbeat_max_age_sec=180
    )
    assert {i.name: i.ok for i in missing.items}["heartbeat_fresh"] is False


def test_read_only_no_writes(monkeypatch, tmp_path) -> None:
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    monkeypatch.chdir(root)
    hb = _fresh_heartbeat(tmp_path)
    build_operational_readiness(_settings(), heartbeat_path=hb)
    assert list((root / "data").iterdir()) == []


def test_first_order_evidence_output_contains_readiness(tmp_path, capsys) -> None:
    from sigforge.cli import admin as admin_mod

    rc = asyncio.run(
        admin_mod.cmd_first_order_evidence(
            SimpleNamespace(
                config_dir=str(Path(__file__).resolve().parents[1] / "config"),
                data_dir=str(tmp_path / "profile"),
                json=True,
            )
        )
    )
    assert rc == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert "operational_readiness" in payload
    assert "items" in payload["operational_readiness"]
