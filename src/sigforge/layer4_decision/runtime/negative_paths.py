"""Negative Path scanner for M5 forbidden edges (C-M5-27).

WP0: catalog + lightweight source scan. Later WPs keep these edges at zero.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ForbiddenEdge:
    name: str
    patterns: tuple[str, ...]
    """Regex patterns matched against file text (case-sensitive unless noted)."""


FORBIDDEN_EDGES: tuple[ForbiddenEdge, ...] = (
    ForbiddenEdge(
        name="Agent→Broker",
        patterns=(
            r"ExchangeClient\s*\(",
            r"create_entry_order\s*\(",
            r"broker\.connect",
            r"from\s+sigforge\.layer5_execution\.exchange",
        ),
    ),
    ForbiddenEdge(
        name="Agent→OrderCommand",
        patterns=(
            r"OrderCommand\s*\(",
            r"from_intent_and_policy\s*\(",
            r"execute_command\s*\(",
        ),
    ),
    ForbiddenEdge(
        name="Plugin→Risk Override",
        patterns=(
            r"risk\.hard_reject\.override",
            r"override_hard_reject",
            r"HardReject\.override",
        ),
    ),
    ForbiddenEdge(
        name="Evolution→Live Config",
        patterns=(
            r"auto_apply\s*=\s*True",
            r"write_live_config\s*\(",
            r"apply_config_without_approval",
        ),
    ),
    ForbiddenEdge(
        name="Replay→CommandBus",
        patterns=(
            r"CommandBus\s*\(",
            r"command_bus\.dispatch\s*\(",
            r"\.dispatch\(\s*CommandEnvelope",
        ),
    ),
)


@dataclass(frozen=True)
class EdgeFinding:
    edge: str
    path: str
    pattern: str
    line: int


def _iter_py_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".py":
            files.append(root)
            continue
        if not root.is_dir():
            continue
        for p in root.rglob("*.py"):
            # Skip pure test doubles if any under src (none today)
            files.append(p)
    return files


def scan_forbidden_edges(roots: list[Path]) -> list[EdgeFinding]:
    """Scan Python sources under roots for forbidden edge patterns.

    Allowlist: flag/settings/negative_paths modules may mention pattern strings
    as data (this file) without counting as a violation.
    """
    allow_name_parts = (
        f"{Path('runtime') / 'negative_paths.py'}",
        f"{Path('runtime') / 'flags.py'}",
    )
    findings: list[EdgeFinding] = []
    compiled: list[tuple[str, re.Pattern[str], str]] = []
    for edge in FORBIDDEN_EDGES:
        for pat in edge.patterns:
            compiled.append((edge.name, re.compile(pat), pat))

    for path in _iter_py_files(roots):
        rel = str(path).replace("\\", "/")
        if any(str(a).replace("\\", "/") in rel for a in allow_name_parts):
            continue
        # Agents / tools / evolution are the surfaces we care about for WP0.
        # Orchestrator may later call OMS via Policy — exclude pipeline-owned
        # order paths outside agents/runtime/json_agents for Agent→OrderCommand
        # is handled by path filter below.
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        lines = text.splitlines()
        for edge_name, cre, pat in compiled:
            if edge_name == "Agent→OrderCommand" and "layer4_decision" in rel:
                # Only agent/runtime/json_agents surfaces (not future pipeline)
                if not any(
                    seg in rel
                    for seg in (
                        "/agents/",
                        "/runtime/",
                        "/json_agents/",
                    )
                ):
                    continue
            if edge_name == "Agent→Broker" and "layer4_decision" in rel:
                if not any(
                    seg in rel
                    for seg in (
                        "/agents/",
                        "/runtime/",
                        "/json_agents/",
                    )
                ):
                    continue
            for i, line in enumerate(lines, start=1):
                if cre.search(line):
                    findings.append(
                        EdgeFinding(
                            edge=edge_name,
                            path=rel,
                            pattern=pat,
                            line=i,
                        )
                    )
    return findings
