from pathlib import Path

from sigforge.layer4_decision.json_agents.loader import load_agent_definition, list_agent_ids


def test_load_trend_follower(tmp_path: Path, monkeypatch):
    agents = Path("config/agents")
    defn = load_agent_definition("trend_follower", agents_dir=agents)
    assert defn.id == "trend_follower"
    assert defn.engine in ("rule", "llm")
    assert "compute_indicators" in defn.tools or "datahub_get_snapshot" in defn.tools


def test_list_agent_ids():
    agents = Path("config/agents")
    ids = list_agent_ids(agents)
    assert "trend_follower" in ids
    assert "funding_carry" in ids
    assert "onchain_flow" in ids
