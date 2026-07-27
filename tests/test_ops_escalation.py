from __future__ import annotations

from sigforge.layer5_execution.ops.escalation import ops_escalate


class FakeKill:
    def __init__(self, raise_on=False):
        self.calls = []
        self.raise_on = raise_on
    def trigger(self, *, reason, source):
        self.calls.append((reason, source))
        if self.raise_on:
            raise RuntimeError("boom")


class FakeFlatten:
    def __init__(self, raise_on=False):
        self.calls = []
        self.raise_on = raise_on
    def request(self, *, reason, source):
        self.calls.append((reason, source))
        if self.raise_on:
            raise RuntimeError("boom")


def test_kill_only():
    k = FakeKill()
    res = ops_escalate(reason="crit", kill_switch=k)
    assert res.actions == [{"action": "kill", "ok": True, "source": "auto:ops"}]
    assert k.calls == [("crit", "auto:ops")]


def test_kill_and_flatten():
    k, f = FakeKill(), FakeFlatten()
    res = ops_escalate(reason="crit", kill_switch=k, emergency_flatten=f, flatten=True)
    kinds = [a["action"] for a in res.actions]
    assert kinds == ["kill", "flatten"]
    assert f.calls == [("crit", "auto:ops")]


def test_no_kill_switch_is_noop():
    res = ops_escalate(reason="x", kill_switch=None)
    assert res.actions == []


def test_kill_raises_records_not_ok_no_throw():
    k = FakeKill(raise_on=True)
    res = ops_escalate(reason="x", kill_switch=k)
    assert res.actions[0]["ok"] is False


def test_flatten_not_requested_when_flag_off():
    k, f = FakeKill(), FakeFlatten()
    res = ops_escalate(reason="x", kill_switch=k, emergency_flatten=f, flatten=False)
    assert [a["action"] for a in res.actions] == ["kill"]
    assert f.calls == []


def test_source_is_auto_ops():
    k = FakeKill()
    ops_escalate(reason="x", kill_switch=k)
    assert k.calls[0][1] == "auto:ops"
