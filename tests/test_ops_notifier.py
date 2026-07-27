from __future__ import annotations

import json

from sigforge.layer5_execution.ops.notifier import Alert, FileNotifier, NullNotifier


def _alert():
    return Alert("ops_heartbeat", "SEV1", "stale", {"age": 300})


def test_alert_to_dict_flattens_payload():
    d = _alert().to_dict()
    assert d["alert_type"] == "ops_heartbeat" and d["severity"] == "SEV1"
    assert d["age"] == 300 and d["message"] == "stale"


def test_null_notifier_ok():
    assert NullNotifier().notify(_alert()) is True


def test_file_notifier_appends_jsonl(tmp_path):
    p = tmp_path / "ops" / "alerts.jsonl"
    n = FileNotifier(p)
    assert n.notify(_alert()) is True
    assert n.notify(_alert()) is True
    lines = p.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["alert_type"] == "ops_heartbeat"


def test_file_notifier_failure_returns_false(tmp_path):
    # Point at a path whose parent is a file -> mkdir/open fails -> False.
    clash = tmp_path / "clash"
    clash.write_text("x", encoding="utf-8")
    n = FileNotifier(clash / "sub" / "a.jsonl")
    assert n.notify(_alert()) is False
