"""WP-IT.2: IT-P03 OrderCommand provenance (Paper/Test; ≠ live readiness).

Prefer test-only assertions against existing fields + WP-IT.1 Ledger wiring.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.adapters.policy_verdict import build_policy_verdict
from sigforge.contracts.order_command import OrderCommand
from sigforge.contracts.policy import PortfolioSizingResult, RiskVerdict
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.order_command_factory import from_intent_and_policy
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import (
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration


def _capture_execute_command(pipe, monkeypatch) -> list[OrderCommand]:
    captured: list[OrderCommand] = []
    original = pipe.oms.execute_command

    def _wrapped(command, *args, **kwargs):
        captured.append(command)
        return original(command, *args, **kwargs)

    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    return captured


def test_it_p03_order_command_traceable(tmp_path, monkeypatch):
    corr = new_correlation_id(prefix="p03")
    ledger = make_ledger(tmp_path)
    intent = make_intent(correlation_id=corr)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    captured = _capture_execute_command(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.risk_passed is True
    assert proposal.approval is not None

    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id=corr)
    assert order.success is True

    assert len(captured) == 1
    command = captured[0]
    assert isinstance(command, OrderCommand)
    assert EventType.ORDER_COMMAND_ISSUED.value in pipe.spine_events

    assert command.intent_id == intent.intent_id
    assert command.correlation_id == corr

    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.allowed is True
    assert command.policy_verdict_ref == pipe.last_policy_verdict.verdict_id
    assert pipe.last_policy_verdict.intent_id == intent.intent_id

    chain = ledger.get_chain(corr)
    stages = [row["stage"] for row in chain]
    assert "POLICY_VERDICT" in stages
    assert "ORDER_COMMAND" in stages
    # Provenance order: verdict fact before command fact on the same correlation_id.
    assert stages.index("POLICY_VERDICT") < stages.index("ORDER_COMMAND")

    verdict_rows = [r for r in chain if r["stage"] == "POLICY_VERDICT"]
    command_rows = [r for r in chain if r["stage"] == "ORDER_COMMAND"]
    assert verdict_rows
    assert command_rows
    assert verdict_rows[-1]["payload"].get("allowed") is True
    assert verdict_rows[-1]["payload"].get("verdict_id") == command.policy_verdict_ref
    assert (
        command_rows[-1]["payload"].get("command_id") == command.command_id
        or command_rows[-1].get("ref_id") == command.command_id
    )
    assert command_rows[-1]["payload"].get("intent_id") == intent.intent_id

    assert repo.count_open_positions() == positions_before + 1


def test_it_p03_order_command_requires_policy_allow(tmp_path, monkeypatch):
    corr = new_correlation_id(prefix="p03-deny")
    intent = make_intent(correlation_id=corr)

    # Factory gate: disallowed PolicyVerdict must not yield an OrderCommand.
    denied = build_policy_verdict(
        intent.intent_id,
        risk_pre=RiskVerdict(stage="PRE", passed=False, reason_codes=["blocked"]),
        sizing=None,
        risk_post=None,
        approval_status="not_required",
    )
    assert denied.allowed is False
    assert (
        from_intent_and_policy(
            intent, denied, equity=Decimal("300"), price=Decimal("100")
        )
        is None
    )

    # Pipeline reject flow: no OMS execute_command (does not re-audit full WP-IT.1).
    ledger = make_ledger(tmp_path)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    captured = _capture_execute_command(pipe, monkeypatch)

    pipe.store.daily_pnl_pct = Decimal("-0.05")
    result = pipe.propose(intent, trace_id=corr)
    assert result.risk_passed is False
    assert captured == []
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events
    assert "ORDER_COMMAND" not in {r["stage"] for r in ledger.get_chain(corr)}
    assert repo.count_open_positions() == 0
