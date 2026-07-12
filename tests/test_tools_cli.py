from __future__ import annotations

import json

from sigforge.cli.main import main


def test_tools_list_includes_new_tools(capsys):
    assert main(["tools", "list"]) == 0
    out = capsys.readouterr().out
    for name in (
        "compute_indicators",
        "datahub_get_snapshot",
        "datahub_get_topic",
        "get_research_summary",
        "get_forecast_summary",
        "get_scenario_summary",
        "get_alpha_gate_summary",
        "datahub_get_funding",
        "datahub_get_onchain",
    ):
        assert name in out
    assert out.count("\n") >= 9


def test_tools_list_json(capsys):
    assert main(["tools", "list", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] >= 9
    names = {row["name"] for row in payload["tools"]}
    assert "get_forecast_summary" in names
    assert "datahub_get_funding" in names
    assert "get_alpha_gate_summary" in names


def test_agent_seats_lists_configured(capsys):
    assert main(["agent", "seats"]) == 0
    out = capsys.readouterr().out
    assert "trend_follower" in out
    assert "funding_carry" in out
    assert "onchain_flow" in out


def test_agent_seats_missing_file_warns(tmp_path, monkeypatch, capsys):
    config_dir = tmp_path / "config"
    agents_dir = config_dir / "agents"
    agents_dir.mkdir(parents=True)
    (config_dir / "sigforge.yaml").write_text(
        "council:\n  json_seats:\n    - trend_follower\n    - missing_seat\n  json_agents_dir: agents\n",
        encoding="utf-8",
    )
    (agents_dir / "trend_follower.json").write_text(
        json.dumps(
            {
                "id": "trend_follower",
                "name": "Trend Follower",
                "engine": "rule",
                "enabled": True,
                "tools": ["get_forecast_summary"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert main(["agent", "seats", "--config-dir", str(config_dir)]) == 0
    out = capsys.readouterr().out
    assert "trend_follower" in out
    assert "missing_seat" in out
    assert "warn" in out.lower() or "missing" in out.lower()
