"""Top-level admin aliases (sf live-gate, sf ops-gate, ...) reach admin.dispatch_legacy."""

import sigforge.cli.admin as admin
from sigforge.cli.main import main


def test_a_legacy_admin_alias_is_dispatched(monkeypatch):
    seen = []

    def fake(command, args):
        seen.append(command)
        return 7

    monkeypatch.setattr(admin, "dispatch_legacy", fake)
    assert main(["live-gate", "--json"]) == 7
    assert seen == ["live-gate"]


def test_other_aliases_run_like_sf_admin(monkeypatch):
    seen = []
    monkeypatch.setattr(admin, "cmd_live_gate", lambda args: seen.append(args.admin_command) or 0)
    assert main(["live-gate", "--json"]) == 0
    assert seen == ["live-gate"]
