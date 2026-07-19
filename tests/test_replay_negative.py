"""WP-M5.8: Replay negative path — no CommandBus / no fact writes."""

from __future__ import annotations

import inspect
from pathlib import Path

from sigforge.layer4_decision.runtime.negative_paths import scan_forbidden_edges
from sigforge.persistence.replay import engine as replay_engine_mod
from sigforge.persistence.replay import assembler as replay_assembler_mod


def test_replay_package_has_no_command_bus_edge():
    roots = [
        Path(replay_engine_mod.__file__).resolve().parent,
    ]
    findings = [
        f
        for f in scan_forbidden_edges(roots)
        if f.edge == "Replay→CommandBus"
    ]
    assert findings == []


def test_assembler_is_pure_read_path():
    src = inspect.getsource(replay_assembler_mod)
    assert "ledger.append" not in src
    assert "store.append" not in src
    assert "CommandBus" not in src
    assert ".dispatch(" not in src
