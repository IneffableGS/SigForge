"""WP-IT.1: IT-N01 Risk Hard Reject + IT-N02 Approval Reject (auditable).

Paper/Test only — NOT production live trading readiness.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.core.events.catalog import EventType
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import (
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration


def _oms_execute_spy(pipe, monkeypatch) -> list[str]:
    calls: list[str] = []
    original = pipe.oms.execute_command

    def _wrapped(*args, **kwargs):
        calls.append("execute_command")
        return original(*args, **kwargs)

    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    return calls


def test_it_n01_risk_hard_reject_auditable(tmp_path, monkeypatch):
    corr = new_correlation_id(prefix="n01")
    ledger = make_ledger(tmp_path)
    intent = make_intent(correlation_id=corr)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    pipe.store.daily_pnl_pct = Decimal("-0.05")
    result = pipe.propose(intent, trace_id=corr)

    assert result.risk_passed is False
    assert result.approval is None
    assert EventType.RISK_PRE_REJECTED.value in pipe.spine_events
    assert EventType.POLICY_VERDICT_RECORDED.value in pipe.spine_events
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events

    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.allowed is False

    chain = ledger.get_chain(corr)
    stages = {row["stage"] for row in chain}
    assert "RISK_PRE" in stages or "POLICY_VERDICT" in stages
    risk_rows = [r for r in chain if r["stage"] == "RISK_PRE"]
    verdict_rows = [r for r in chain if r["stage"] == "POLICY_VERDICT"]
    if risk_rows:
        assert risk_rows[0]["payload"].get("passed") is False
    if verdict_rows:
        assert verdict_rows[0]["payload"].get("allowed") is False
    assert "ORDER_COMMAND" not in stages

    assert oms_calls == []
    assert repo.count_open_positions() == positions_before == 0


def test_it_n02_approval_reject_auditable(tmp_path, monkeypatch):
    corr = new_correlation_id(prefix="n02")
    ledger = make_ledger(tmp_path)
    intent = make_intent(correlation_id=corr)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    result = pipe.propose(intent, trace_id=corr)
    assert result.risk_passed is True
    assert result.approval is not None
    approval_id = result.approval.approval_id

    pipe.reject(approval_id, reason="integration-approval-reject", trace_id=corr)

    assert EventType.APPROVAL_DENIED.value in pipe.spine_events
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events

    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.allowed is False
    assert pipe.last_policy_verdict.approval_status == "rejected"

    chain = ledger.get_chain(corr)
    stages = {row["stage"] for row in chain}
    assert "APPROVAL" in stages
    approval_rows = [r for r in chain if r["stage"] == "APPROVAL"]
    assert approval_rows
    assert approval_rows[0]["payload"].get("approval_status") == "rejected"
    verdict_rows = [r for r in chain if r["stage"] == "POLICY_VERDICT"]
    if verdict_rows:
        assert verdict_rows[0]["payload"].get("allowed") is False
        assert verdict_rows[0]["payload"].get("approval_status") == "rejected"
    assert "ORDER_COMMAND" not in stages

    assert oms_calls == []
    assert repo.count_open_positions() == positions_before == 0
