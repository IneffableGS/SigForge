"""Sprint 5 Commit 1: unified read-only observability status aggregation."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer7_evolution.observability.status import (
    build_observability_status,
)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _seed_sources(tmp_path: Path) -> None:
    _write_json(
        tmp_path / "health" / "sigforge_heartbeat.json",
        {
            "service_instance_id": "svc-test",
            "pid": 1,
            "profile_role": "trading",
            "last_heartbeat_at": "2026-08-09T00:00:00Z",
            "uptime_sec": 120.0,
            "safety_state": "normal",
        },
    )
    _write_json(
        tmp_path / "health" / "watchdog_state.json",
        {
            "last_run": "2026-08-09T00:00:00Z",
            "raised": [{"alert_type": "process_dead"}],
            "recovered": [],
            "dedup": {"process_dead": 1},
        },
    )
    _write_json(
        tmp_path / "ops" / "recovery-report-20260809T000000Z.json",
        {"phase": "startup", "exit_code": 0, "recovered": True},
    )
    _write_json(
        tmp_path / "ops" / "recovery-report-20260808T000000Z.json",
        {"phase": "startup", "exit_code": 1, "recovered": False},
    )


def _settings():
    return SimpleNamespace(alerts=SimpleNamespace(push_channel="feishu_app"))


def test_status_aggregates_all_sections(tmp_path) -> None:
    _seed_sources(tmp_path)
    status = build_observability_status(tmp_path, settings=_settings())
    payload = status.to_dict()
    assert payload["read_only"] is True
    assert payload["runtime_health"]["available"] is True
    assert payload["runtime_health"]["payload"]["profile_role"] == "trading"
    assert payload["watchdog"]["available"] is True
    assert payload["watchdog"]["payload"]["last_run"] == "2026-08-09T00:00:00Z"
    assert payload["recovery"]["available"] is True
    assert payload["recovery"]["count"] == 2
    assert "recovery-report-20260809T000000Z.json" in payload["recovery"]["latest"]
    assert payload["alerts_channel"]["push_channel"] == "feishu_app"


def test_missing_sources_degrade_independently(tmp_path) -> None:
    status = build_observability_status(tmp_path, settings=_settings())
    payload = status.to_dict()
    assert payload["runtime_health"]["available"] is False
    assert payload["watchdog"]["available"] is False
    assert payload["recovery"]["available"] is False
    assert payload["incidents"]["available"] is False
    assert payload["alerts_channel"]["push_channel"] == "feishu_app"


def test_status_is_read_only_no_writes(monkeypatch, tmp_path) -> None:
    canonical_root = tmp_path / "repo"
    (canonical_root / "data").mkdir(parents=True)
    monkeypatch.chdir(canonical_root)
    data_dir = tmp_path / "profile"
    _seed_sources(data_dir)
    before = {
        str(p.relative_to(data_dir)): p.read_bytes()
        for p in data_dir.rglob("*")
        if p.is_file()
    }
    build_observability_status(data_dir, settings=_settings())
    after = {
        str(p.relative_to(data_dir)): p.read_bytes()
        for p in data_dir.rglob("*")
        if p.is_file()
    }
    assert after == before
    assert list((canonical_root / "data").iterdir()) == []


def test_cli_observability_status(tmp_path, capsys) -> None:
    from sigforge.cli import admin as admin_mod

    _seed_sources(tmp_path)
    rc = admin_mod.cmd_observability_status(
        SimpleNamespace(
            config_dir=str(Path(__file__).resolve().parents[1] / "config" / "small_live"),
            data_dir=str(tmp_path),
            json=True,
        )
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["read_only"] is True
    assert payload["runtime_health"]["available"] is True
