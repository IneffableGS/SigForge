from __future__ import annotations

import ast
from pathlib import Path

PLANE = {
    "cli": "Control",
    "api": "Control",
    "tui": "Control",
    "ui": "Control",
    "application": "Control",
    "workflow": "Control",
    "notifications": "Control",
    "layer0_universe": "Cognition",
    "layer1_data": "Cognition",
    "layer2_forecast": "Cognition",
    "layer2_factor": "Cognition",
    "layer2_graph": "Cognition",
    "layer3_research": "Cognition",
    "layer3_scenario": "Cognition",
    "layer4_decision": "Cognition",
    "intelligence": "Cognition",
    "layer6_memory": "Cognition",
    "layer5_execution": "Execution+Policy",
    "layer7_evolution": "Evolution",
    "promotion": "Evolution",  # canonical promotion gate, moved out of layer7_evolution (HG-BATCH-1026C)
    "contracts": "CrossCutting",
    "core": "CrossCutting",
    "persistence": "CrossCutting",
    "audit": "CrossCutting",
    "governance": "CrossCutting",
    "research_data": "CrossCutting",
    "indicators": "CrossCutting",
    "pilot": "Control",
}


def top_of(module: str) -> str:
    rest = module[len("sigforge.") :] if module.startswith("sigforge.") else module
    return rest.split(".")[0] if rest else ""


def collect_import_edges(src_root: Path) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for path in src_root.rglob("*.py"):
        rel = path.relative_to(src_root).as_posix().removesuffix(".py").replace("/", ".")
        src = top_of(rel)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("sigforge.")
            ):
                edges.setdefault(src, set()).add(top_of(node.module))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("sigforge."):
                        edges.setdefault(src, set()).add(top_of(alias.name))
    return edges


def find_sccs(adj: dict[str, set[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []
    counter = 0

    def strongconnect(node: str) -> None:
        nonlocal counter
        index[node] = low[node] = counter
        counter += 1
        stack.append(node)
        on_stack.add(node)
        for nxt in sorted(adj.get(node, set())):
            if nxt not in index:
                strongconnect(nxt)
                low[node] = min(low[node], low[nxt])
            elif nxt in on_stack:
                low[node] = min(low[node], index[nxt])
        if low[node] == index[node]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == node:
                    break
            sccs.append(sorted(comp))

    for node in sorted(adj):
        if node not in index:
            strongconnect(node)
    return [c for c in sccs if len(c) > 1]
