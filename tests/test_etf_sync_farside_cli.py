from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.cli import admin
from sigforge.cli.main import main as cli_main


def test_cmd_etf_sync_farside_ok(monkeypatch, tmp_path, capsys):
    settings = SimpleNamespace(
        data_providers=SimpleNamespace(etf_flow=SimpleNamespace(dir="etf_flow")),
    )

    def fake_sync(assets, *, out_dir):
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        paths = []
        for asset in assets:
            path = Path(out_dir) / f"{asset}.json"
            path.write_text("{}", encoding="utf-8")
            paths.append({"asset": asset, "path": str(path)})
        return {"ok": paths, "fail": {}}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_sigforge_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.farside_etf.sync_farside_all",
        fake_sync,
    )

    args = argparse.Namespace(asset="btc", json=True)
    assert admin.cmd_etf_sync_farside(args) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["requested"] == ["btc"]
    assert payload["fail"] == {}
    assert payload["ok"][0]["asset"] == "btc"
    assert (tmp_path / "data" / "etf_flow" / "btc.json").is_file()


def test_cmd_etf_sync_farside_partial_fail_exits_one(monkeypatch, tmp_path, capsys):
    settings = SimpleNamespace(
        data_providers=SimpleNamespace(etf_flow=SimpleNamespace(dir="etf_flow")),
    )

    def fake_sync(assets, *, out_dir):
        return {
            "ok": [{"asset": "btc", "path": str(Path(out_dir) / "btc.json")}],
            "fail": {"eth": "boom"},
        }

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_sigforge_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.farside_etf.sync_farside_all",
        fake_sync,
    )

    assert cli_main(["admin", "etf-sync-farside", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert "eth" in payload["fail"]
    assert len(payload["ok"]) == 1
