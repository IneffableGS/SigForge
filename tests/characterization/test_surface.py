"""Characterization tests: lock the external CLI/HTTP surface during refactors.

A failure here means the public surface changed. If the change is intended,
regenerate the goldens with scripts/dev/regen_characterization_golden.py and
review the diff.
"""

from __future__ import annotations

import json
from pathlib import Path

from ._surface import api_routes, cli_commands, probe_get_endpoints

GOLDEN = Path(__file__).parent / "golden"


def _golden(name: str):
    return json.loads(GOLDEN.joinpath(name).read_text(encoding="utf-8"))


def test_cli_command_surface_unchanged():
    assert cli_commands() == _golden("cli_commands.json")


def test_api_route_table_unchanged(tmp_path):
    assert api_routes(tmp_path) == _golden("api_routes.json")


def test_offline_get_endpoints_unchanged(tmp_path):
    assert probe_get_endpoints(tmp_path) == _golden("api_get_probe.json")
