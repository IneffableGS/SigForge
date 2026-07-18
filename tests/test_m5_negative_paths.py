"""WP0: Negative Path gate skeleton (C-M5-27).

Forbidden edges (must remain absent):
  Agent → Broker
  Agent → OrderCommand
  Plugin → Risk Override
  Evolution → Live Config
  Replay → CommandBus
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer4_decision.runtime.negative_paths import (
    FORBIDDEN_EDGES,
    scan_forbidden_edges,
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src" / "sigforge"


def test_forbidden_edges_catalog_complete():
    names = {e.name for e in FORBIDDEN_EDGES}
    assert names == {
        "Agent→Broker",
        "Agent→OrderCommand",
        "Plugin→Risk Override",
        "Evolution→Live Config",
        "Replay→CommandBus",
    }


def test_no_known_forbidden_edges_in_m5_surfaces():
    """Scan AI / evolution / replay surfaces for known bypass patterns."""
    roots = [
        _SRC / "layer4_decision",
        _SRC / "layer7_evolution",
        _SRC / "intelligence" / "tools",
    ]
    # Replay package may not exist until WP-M5.8; skip if missing
    replay = _SRC / "persistence" / "replay"
    if replay.is_dir():
        roots.append(replay)
    app_replay = _SRC / "application" / "decision_replay.py"
    paths = list(roots)
    if app_replay.is_file():
        paths.append(app_replay)

    findings = scan_forbidden_edges(paths)
    assert findings == [], f"forbidden edges found: {findings}"


@pytest.mark.parametrize(
    "edge_name",
    [
        "Agent→Broker",
        "Agent→OrderCommand",
        "Plugin→Risk Override",
        "Evolution→Live Config",
        "Replay→CommandBus",
    ],
)
def test_each_forbidden_edge_has_scanner_rule(edge_name: str):
    assert any(e.name == edge_name and e.patterns for e in FORBIDDEN_EDGES)
