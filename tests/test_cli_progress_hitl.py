from __future__ import annotations

from types import SimpleNamespace

from sigforge.cli.trade import _should_interactive_confirm


def test_hitl_skipped_with_confirm(monkeypatch):
    monkeypatch.setattr("sigforge.cli.trade.sys.stdin.isatty", lambda: True)
    args = SimpleNamespace(confirm=True, json=False, dry_run=False)
    assert _should_interactive_confirm(args, None, auto_confirm=False) is False


def test_hitl_skipped_when_auto_confirm(monkeypatch):
    monkeypatch.setattr("sigforge.cli.trade.sys.stdin.isatty", lambda: True)
    args = SimpleNamespace(confirm=False, json=False, dry_run=False)
    assert _should_interactive_confirm(args, None, auto_confirm=True) is False


def test_hitl_skipped_non_tty(monkeypatch):
    monkeypatch.setattr("sigforge.cli.trade.sys.stdin.isatty", lambda: False)
    args = SimpleNamespace(confirm=False, json=False, dry_run=False)
    assert _should_interactive_confirm(args, None, auto_confirm=False) is False


def test_hitl_allowed_on_tty(monkeypatch):
    monkeypatch.setattr("sigforge.cli.trade.sys.stdin.isatty", lambda: True)
    args = SimpleNamespace(confirm=False, json=False, dry_run=False)
    assert _should_interactive_confirm(args, None, auto_confirm=False) is True
