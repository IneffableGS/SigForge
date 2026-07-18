"""M0 one-shot dependency scan. Read-only analysis helper; not part of product."""
from __future__ import annotations

import ast
import os
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "sigforge"

# Target plane assignment for top-level packages
PLANE = {
    "cli": "Control",
    "api": "Control",
    "tui": "Control",
    "ui": "Control",
    "application": "Control",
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
    "layer5_execution": "Execution+Policy",  # mixed today
    "layer7_evolution": "Evolution",
    "workflow": "Control",  # experimental control-side
    "contracts": "CrossCutting",
    "core": "CrossCutting",
    "persistence": "CrossCutting",
    "audit": "CrossCutting",
    "notifications": "Control",
}

FORBIDDEN_CROSS = [
    # (src_plane_substr, dst_plane_substr, reason)
]


def top_of(mod: str) -> str:
    rest = mod[len("sigforge.") :] if mod.startswith("sigforge.") else mod
    return rest.split(".")[0] if rest else ""


def file_top(rel: str) -> str:
    parts = rel.split("/")
    return parts[0].replace(".py", "")


edges: dict[str, set[str]] = defaultdict(set)
file_edges: list[tuple[str, str, str]] = []
loc: dict[str, int] = defaultdict(int)
broker_hits: list[tuple[str, int, str]] = []
create_order_hits: list[tuple[str, int, str]] = []

BROKER_RE = re.compile(
    r"create_order|create_entry_order|ExchangeClient|BinanceExchange|ccxt|SignalBridge|execute_intent",
    re.I,
)

for path in ROOT.rglob("*.py"):
    rel = path.relative_to(ROOT).as_posix()
    src_top = file_top(rel)
    try:
        src = path.read_text(encoding="utf-8")
    except OSError:
        continue
    loc[src_top] += src.count("\n") + 1
    for i, line in enumerate(src.splitlines(), 1):
        if BROKER_RE.search(line) and "test" not in rel:
            # record interesting hits outside exchange/bridge ideally
            if any(
                x in rel
                for x in (
                    "layer3_",
                    "layer4_",
                    "layer2_",
                    "layer1_",
                    "layer0_",
                    "intelligence",
                    "cli/",
                    "application/",
                )
            ):
                broker_hits.append((rel, i, line.strip()[:120]))
        if re.search(r"create_entry_order|create_order\(", line) and "exchange" not in rel:
            create_order_hits.append((rel, i, line.strip()[:120]))
    try:
        tree = ast.parse(src)
    except SyntaxError:
        continue
    for node in ast.walk(tree):
        mods: list[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names if a.name.startswith("sigforge")]
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("sigforge"):
            mods = [node.module]
        for mod in mods:
            dst = top_of(mod)
            if not dst or dst == src_top:
                continue
            edges[src_top].add(dst)
            file_edges.append((rel, src_top, dst))

# cycles (naive SCC on tops)
from typing import Iterable


def find_cycles(adj: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    nodes = set(adj) | {d for vs in adj.values() for d in vs}
    index = 0
    stack: list[str] = []
    onstack: set[str] = set()
    idx: dict[str, int] = {}
    low: dict[str, int] = {}
    sccs: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index
        idx[v] = index
        low[v] = index
        index += 1
        stack.append(v)
        onstack.add(v)
        for w in adj.get(v, ()):
            if w not in idx:
                strongconnect(w)
                low[v] = min(low[v], low[w])
            elif w in onstack:
                low[v] = min(low[v], idx[w])
        if low[v] == idx[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                onstack.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))

    for n in sorted(nodes):
        if n not in idx:
            strongconnect(n)
    return sccs


# plane-violating edges
violations = []
for src, dsts in sorted(edges.items()):
    sp = PLANE.get(src, "Unknown")
    for dst in sorted(dsts):
        dp = PLANE.get(dst, "Unknown")
        # Cognition should not import Execution+Policy internals except via contracts/events ideally
        if sp == "Cognition" and dst == "layer5_execution":
            violations.append((src, dst, "Cognition -> layer5_execution (Policy/Execution)"))
        if sp == "Cognition" and dst == "layer7_evolution":
            # soft: evolution from cognition
            pass
        if src in ("layer3_research", "layer3_scenario", "layer2_forecast", "layer2_factor") and dst == "layer5_execution":
            violations.append((src, dst, "Research/Prediction -> Execution package"))
        if src == "cli" and dst == "layer5_execution":
            violations.append((src, dst, "CLI -> layer5_execution (Control should not own execution internals)"))

cycles = find_cycles(edges)

print("=== EDGES ===")
for s in sorted(edges):
    print(f"{s}|{PLANE.get(s,'?')}|{','.join(sorted(edges[s]))}")

print("=== LOC ===")
for s, n in sorted(loc.items(), key=lambda x: -x[1])[:25]:
    print(f"{s}|{n}")

print("=== CYCLES ===")
for c in cycles:
    print(",".join(c))

print("=== PLANE_VIOLATIONS ===")
for v in violations:
    print(f"{v[0]}->{v[1]}|{v[2]}")

print("=== BROKER_HITS_COGNITION_CONTROL ===")
for h in broker_hits[:80]:
    print(f"{h[0]}:{h[1]}|{h[2]}")

print("=== CREATE_ORDER_OUTSIDE_EXCHANGE ===")
for h in create_order_hits[:40]:
    print(f"{h[0]}:{h[1]}|{h[2]}")
