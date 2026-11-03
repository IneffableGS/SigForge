from __future__ import annotations

import argparse
import asyncio
import json
from types import SimpleNamespace

from sigforge.cli import admin
from sigforge.cli.main import main as cli_main
from sigforge.layer7_evolution.alpha.ops_gate import OpsCheck, OpsGateResult


BUILDS: list[dict] = []


def _fake_app(**kwargs):
    BUILDS.append(kwargs)
    return SimpleNamespace(
        evaluation_ledger=object(),
        pipeline=None,
        settings=SimpleNamespace(
            alpha=object(),
            execution=SimpleNamespace(
                capital_thin_limits_v0=False,
                ops_gate_phases_v0=False,
            ),
            capital_thin_limits=SimpleNamespace(live_capital_max_usdt=1000.0),
        ),
    )


def _patch_ops_gate(monkeypatch, result: OpsGateResult):
    from sigforge.layer7_evolution.alpha import ops_gate

    monkeypatch.setattr(admin, "analysis_app", _fake_app)
    monkeypatch.setattr(
        ops_gate,
        "evaluate_ops_gate",
        lambda ledger, alpha_settings, **kwargs: result,
    )


async def _fake_full_alpha_report(app):
    return object()


def test_ops_gate_json_go_exits_zero(monkeypatch, capsys):
    result = OpsGateResult(
        verdict="go",
        checks=[OpsCheck("samples", "pass", 10, 10)],
        reason="all required ops checks passed",
    )
    _patch_ops_gate(monkeypatch, result)

    assert cli_main(["admin", "ops-gate", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "go"
    assert payload["checks"][0]["key"] == "samples"


def test_ops_gate_json_disabled_exits_zero(monkeypatch, capsys):
    _patch_ops_gate(
        monkeypatch,
        OpsGateResult(verdict="disabled", checks=[], reason="ops_gate disabled"),
    )

    assert cli_main(["admin", "ops-gate", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "disabled"


def test_ops_gate_json_no_go_exits_one(monkeypatch, capsys):
    result = OpsGateResult(
        verdict="no_go",
        checks=[OpsCheck("samples", "fail", 1, 10, "need more live samples")],
        reason="samples: need more live samples",
    )
    _patch_ops_gate(monkeypatch, result)

    assert cli_main(["admin", "ops-gate", "--json"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "no_go"
    assert payload["checks"][0]["status"] == "fail"


def test_daily_alpha_pushes_ops_gate_summary(monkeypatch, tmp_path):
    from sigforge.layer7_evolution.alpha import api_helpers, ops_gate, report, sample_progress
    from sigforge.notifications import feishu

    sent: list[str] = []
    ops_result = OpsGateResult(
        verdict="no_go",
        checks=[OpsCheck("samples", "fail", 1, 10, "need more live samples")],
        reason="samples: need more live samples",
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(admin, "analysis_app", _fake_app)
    monkeypatch.setattr(api_helpers, "build_full_alpha_report", _fake_full_alpha_report)
    monkeypatch.setattr(report, "render_text", lambda report_obj: "alpha report")
    monkeypatch.setattr(report, "render_json", lambda report_obj: "{}")
    monkeypatch.setattr(sample_progress, "build_live_sample_progress", lambda ledger, alpha: object())
    monkeypatch.setattr(sample_progress, "render_sample_progress_feishu", lambda progress: "sample progress")
    monkeypatch.setattr(ops_gate, "evaluate_ops_gate", lambda ledger, alpha, **kwargs: ops_result)
    monkeypatch.setattr(
        ops_gate,
        "render_ops_gate_feishu",
        lambda result: f"OPS GATE {result.verdict}",
        raising=False,
    )

    class FakeFeishuNotifier:
        def send_text(self, text: str):
            sent.append(text)
            return {"ok": True}

    monkeypatch.setattr(feishu, "FeishuNotifier", FakeFeishuNotifier)

    code = admin.cmd_daily_alpha(argparse.Namespace(no_push_feishu=False, quiet=True))

    assert code == 0
    assert sent == ["OPS GATE no_go"]


def test_doctor_prints_ops_gate_verdict(monkeypatch, capsys):
    from sigforge.application import connectivity
    from sigforge.core.config import settings as settings_mod
    from sigforge.layer7_evolution.alpha import ops_gate

    async def fake_probe_testnet_connectivity(*, symbol, settings, **kwargs):
        return {
            "ok": True,
            "symbol": symbol,
            "ohlcv_bars": 100,
            "last_close": 100.0,
            "funding_rate": 0.0,
            "open_interest": 1.0,
            "fear_greed_index": 50,
        }

    result = OpsGateResult(
        verdict="go",
        checks=[OpsCheck("samples", "pass", 50, 50)],
        reason="all required ops checks passed",
    )
    monkeypatch.setattr(settings_mod, "load_sigforge_settings", lambda: SimpleNamespace(alpha=object()))
    monkeypatch.setattr(connectivity, "probe_testnet_connectivity", fake_probe_testnet_connectivity)
    monkeypatch.setattr(admin, "analysis_app", _fake_app)
    monkeypatch.setattr(ops_gate, "evaluate_ops_gate", lambda ledger, alpha, **kwargs: result)

    code = asyncio.run(
        admin.cmd_doctor(
            argparse.Namespace(
                symbol="BTC/USDT",
                market_data=False,
                news_feeds=False,
                secrets=False,
                layer_health=False,
                model_health=False,
                model_health_runtime=False,
                model_health_embedding=False,
                json=False,
            )
        )
    )

    assert code == 0
    assert "ops_gate verdict=go" in capsys.readouterr().out


def test_ops_gate_builds_the_app_without_l6_memory(monkeypatch, capsys):
    # FX-34: the read-only gate must not open the memory layer Chroma store.
    BUILDS.clear()
    _patch_ops_gate(monkeypatch, OpsGateResult(verdict="disabled", checks=[], reason="ops_gate disabled"))
    assert cli_main(["admin", "ops-gate", "--json"]) == 0
    assert BUILDS and BUILDS[0].get("with_memory") is False
