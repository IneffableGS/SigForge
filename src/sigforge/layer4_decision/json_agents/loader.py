from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer4_decision.json_agents.schema import AgentDefinition


def list_agent_ids(agents_dir: str | Path) -> list[str]:
    root = Path(agents_dir)
    if not root.is_dir():
        return []
    return sorted(p.stem for p in root.glob("*.json") if p.is_file())


def load_agent_definition(
    agent_id: str,
    agents_dir: str | Path,
) -> AgentDefinition:
    path = Path(agents_dir) / f"{agent_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"agent definition not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    defn = AgentDefinition.model_validate(raw)
    if defn.id != agent_id:
        raise ValueError(f"agent id mismatch: file {agent_id}.json has id={defn.id!r}")
    return defn
