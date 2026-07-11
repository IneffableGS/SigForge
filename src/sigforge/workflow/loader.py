from __future__ import annotations

from pathlib import Path

import yaml

from sigforge.workflow.schema import WorkflowDef


def load_workflow(path: str | Path) -> WorkflowDef:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"workflow not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"workflow YAML must be a mapping: {p}")
    return WorkflowDef.model_validate(raw)


def list_workflows(workflows_dir: str | Path) -> list[str]:
    root = Path(workflows_dir)
    if not root.is_dir():
        return []
    return sorted(p.stem for p in root.glob("*.yaml") if p.is_file())


def validate_workflow_graph(wf: WorkflowDef) -> None:
    """Raise ValueError on unknown needs or cycles."""
    node_ids = set(wf.nodes)
    for nid, node in wf.nodes.items():
        for dep in node.needs:
            if dep not in node_ids:
                raise ValueError(f"unknown need {dep!r} referenced by node {nid!r}")
    topological_layers(wf)


def topological_layers(wf: WorkflowDef) -> list[list[str]]:
    """Kahn layering; raises ValueError('cycle ...') if a cycle exists."""
    indegree: dict[str, int] = {nid: 0 for nid in wf.nodes}
    children: dict[str, list[str]] = {nid: [] for nid in wf.nodes}
    for nid, node in wf.nodes.items():
        for dep in node.needs:
            if dep not in wf.nodes:
                raise ValueError(f"unknown need {dep!r} referenced by node {nid!r}")
            children[dep].append(nid)
            indegree[nid] += 1

    layers: list[list[str]] = []
    ready = sorted(nid for nid, d in indegree.items() if d == 0)
    seen = 0
    while ready:
        layers.append(list(ready))
        next_ready: list[str] = []
        for nid in ready:
            seen += 1
            for child in children[nid]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    next_ready.append(child)
        ready = sorted(next_ready)

    if seen != len(wf.nodes):
        raise ValueError("cycle detected in workflow graph")
    return layers
