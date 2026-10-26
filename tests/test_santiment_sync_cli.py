from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.cli import admin
from sigforge.cli.main import main as cli_main


def test_cmd_santiment_sync_ok(monkeypatch, tmp_path, capsys):
    settings = SimpleNamespace(
        data_providers=SimpleNamespace(
            santiment=SimpleNamespace(
                enabled=True,
                cache_dir="santiment",
                slugs=["bitcoin", "ethereum"],
                metrics=["exchange_inflow", "social_volume_total"],
            )
        ),
    )

    async def fake_sync(*, cache_dir, api_key, slugs=None, metrics=None, today=None):
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        paths = []
        for slug in slugs or []:
            for metric in metrics or []:
                path = Path(cache_dir) / slug / f"{metric}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}", encoding="utf-8")
                paths.append({"slug": slug, "metric": metric, "path": str(path)})
        return {"ok": paths, "fail": {}}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SANTIMENT_API_KEY", "test-key")
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_sigforge_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_provider_env_settings",
        lambda: SimpleNamespace(santiment_api_key="test-key"),
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.santiment.sync.sync_santiment_all",
        fake_sync,
    )

    args = argparse.Namespace(slug="bitcoin", json=True)
    assert admin.cmd_santiment_sync(args) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["requested"]["slugs"] == ["bitcoin"]
    assert payload["requested"]["metrics"] == ["exchange_inflow", "social_volume_total"]
    assert payload["fail"] == {}
    assert payload["ok"][0]["slug"] == "bitcoin"
    assert (tmp_path / "data" / "santiment" / "bitcoin" / "exchange_inflow.json").is_file()


def test_cmd_santiment_sync_missing_key_exits_one(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SANTIMENT_API_KEY", raising=False)
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_provider_env_settings",
        lambda: SimpleNamespace(santiment_api_key=""),
    )

    assert cli_main(["admin", "santiment-sync", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert "SANTIMENT_API_KEY" in payload["error"]


def test_cmd_santiment_sync_partial_fail_exits_one(monkeypatch, tmp_path, capsys):
    settings = SimpleNamespace(
        data_providers=SimpleNamespace(
            santiment=SimpleNamespace(
                enabled=True,
                cache_dir="santiment",
                slugs=["bitcoin", "ethereum"],
                metrics=["exchange_inflow"],
            )
        ),
    )

    async def fake_sync(*, cache_dir, api_key, slugs=None, metrics=None, today=None):
        return {
            "ok": [
                {
                    "slug": "bitcoin",
                    "metric": "exchange_inflow",
                    "path": str(Path(cache_dir) / "bitcoin" / "exchange_inflow.json"),
                }
            ],
            "fail": {"ethereum/exchange_inflow": "boom"},
        }

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SANTIMENT_API_KEY", "test-key")
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_sigforge_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        "sigforge.core.config.settings.load_provider_env_settings",
        lambda: SimpleNamespace(santiment_api_key="test-key"),
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.santiment.sync.sync_santiment_all",
        fake_sync,
    )

    assert cli_main(["admin", "santiment-sync", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert "ethereum/exchange_inflow" in payload["fail"]
    assert len(payload["ok"]) == 1


def test_cmd_santiment_sync_uses_per_slug_metrics(monkeypatch, tmp_path, capsys):
    settings = SimpleNamespace(data_providers=SimpleNamespace(santiment=SimpleNamespace(
        enabled=True, cache_dir="santiment", slugs=["bitcoin", "solana"],
        metrics=["exchange_inflow", "social_volume_total"], slug_metrics={"solana": ["social_volume_total"]})))
    calls = []

    async def fake_sync(*, cache_dir, api_key, slugs=None, metrics=None, today=None):
        calls.append((tuple(slugs), tuple(metrics)))
        return {"ok": [{"slug": s, "metric": m, "path": "x"} for s in slugs for m in metrics], "fail": {}}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sigforge.core.config.settings.load_sigforge_settings", lambda: settings)
    monkeypatch.setattr("sigforge.core.config.settings.load_provider_env_settings",
                        lambda: SimpleNamespace(santiment_api_key="test-key"))
    monkeypatch.setattr("sigforge.layer1_data.sources.santiment.sync.sync_santiment_all", fake_sync)

    assert admin.cmd_santiment_sync(argparse.Namespace(slug=None, json=True)) == 0
    assert calls == [(("bitcoin",), ("exchange_inflow", "social_volume_total")),
                     (("solana",), ("social_volume_total",))]
    payload = json.loads(capsys.readouterr().out)
    assert payload["requested"]["metrics_by_slug"]["solana"] == ["social_volume_total"]
    assert len(payload["ok"]) == 3
