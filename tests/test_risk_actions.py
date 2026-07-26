"""Phase 3C-3: Risk -> Safety action mapping (fake Safety endpoints)."""

from __future__ import annotations

from sigforge.layer5_execution.risk.actions import apply_risk_action
from sigforge.layer5_execution.risk.risk_rules import RiskDecision, RiskVerdict


class FakeKill:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def trigger(self, *, reason: str, source: str, **kwargs) -> object:
        self.calls.append({"reason": reason, "source": source})
        return object()


class FakeFlatten:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def request(self, *, reason: str, source: str, **kwargs) -> object:
        self.calls.append({"reason": reason, "source": source})
        return object()


def _dec(verdict: RiskVerdict, rule_id: str) -> RiskDecision:
    return RiskDecision(verdict=verdict, rule_id=rule_id, reason="t")


def test_allow_no_safety_call() -> None:
    kill = FakeKill()
    res = apply_risk_action(_dec(RiskVerdict.ALLOW, "OK"), kill_switch=kill)
    assert kill.calls == []
    assert res.kill_triggered is False


def test_warn_no_safety_call() -> None:
    kill = FakeKill()
    res = apply_risk_action(_dec(RiskVerdict.WARN, "DAILY_LOSS"), kill_switch=kill)
    assert kill.calls == []
    assert res.kill_triggered is False


def test_halt_triggers_kill_auto_risk() -> None:
    kill = FakeKill()
    res = apply_risk_action(_dec(RiskVerdict.HALT, "DAILY_LOSS"), kill_switch=kill)
    assert len(kill.calls) == 1
    assert kill.calls[0]["source"] == "auto:risk"
    assert kill.calls[0]["reason"] == "DAILY_LOSS"
    assert res.kill_triggered is True
    assert res.flatten_requested is False


def test_emergency_triggers_kill_and_flatten() -> None:
    kill = FakeKill()
    flat = FakeFlatten()
    res = apply_risk_action(
        _dec(RiskVerdict.EMERGENCY, "RISK_STATE_DEGRADED"),
        kill_switch=kill,
        emergency_flatten=flat,
    )
    assert kill.calls[0]["source"] == "auto:risk_unrecoverable"
    assert flat.calls[0]["source"] == "auto:risk_unrecoverable"
    assert res.kill_triggered is True
    assert res.flatten_requested is True


def test_emergency_without_flatten_still_kills() -> None:
    kill = FakeKill()
    res = apply_risk_action(
        _dec(RiskVerdict.EMERGENCY, "X"), kill_switch=kill, emergency_flatten=None
    )
    assert res.kill_triggered is True
    assert res.flatten_requested is False
