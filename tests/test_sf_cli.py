from __future__ import annotations

from sigforge.cli import sf as sf_module


def test_sf_help(capsys):
    assert sf_module.main([]) == 0
    out = capsys.readouterr().out
    assert "sf status" in out
    assert "passthrough" in out.lower() or "sig-forge" in out


def test_sf_passthrough_dispatches(monkeypatch):
    import importlib

    seen: list[list[str]] = []

    def fake_cli_main(argv):
        seen.append(list(argv))
        return 0

    cli_mod = importlib.import_module("sigforge.cli.main")
    monkeypatch.setattr(cli_mod, "main", fake_cli_main)
    assert sf_module.main(["analyze", "BTC/USDT"]) == 0
    assert seen == [["analyze", "BTC/USDT"]]


def test_sf_ingest_on_unix(monkeypatch):
    import importlib
    import sys

    seen: list[list[str]] = []

    def fake_cli_main(argv):
        seen.append(list(argv))
        return 0

    monkeypatch.setattr(sys, "platform", "linux")
    cli_mod = importlib.import_module("sigforge.cli.main")
    monkeypatch.setattr(cli_mod, "main", fake_cli_main)
    assert sf_module.main(["ingest", "--json"]) == 0
    assert seen == [["admin", "fill-ingest", "--json"]]
