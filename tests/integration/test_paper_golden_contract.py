"""WP-G01-A: Paper Golden Contract (IT-G01 / G01-A).

Paper/Test auditable Golden Chain — NOT production Event Golden (G01-B).
NOT live trading readiness. Replay / EventStore are NOT PASS criteria.

TRADE_INTENT / OUTCOME: test glue projection only, not automatic production emission.
"""

from __future__ import annotations

import pytest

from sigforge.application.outcome import build_outcome
from sigforge.application.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.contracts.order_command import OrderCommand
from sigforge.core.events.catalog import EventType
from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import (
    assert_event_subsequence,
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration

# Observation (non-PASS): EventStore / ReplayEngine not validated in G01-A (Obs-E1/R2).


def _capture_execute_command(pipe, monkeypatch) -> list[OrderCommand]:
    captured: list[OrderCommand] = []
    original = pipe.oms.execute_command

    def _wrapped(command, *args, **kwargs):
        captured.append(command)
        return original(command, *args, **kwargs)

    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    return captured


def _project_trade_intent_glue(
    projector: DecisionLedgerProjector,
    *,
    correlation_id: str,
    intent,
) -> None:
    """test glue projection only, not automatic production emission."""
    projector.project_sync(
        EventEnvelope(
            event_type=EventType.TRADE_INTENT.value,
            correlation_id=correlation_id,
            producer="tests.integration.wp_g01a_glue",
            schema_version="v1",
            payload=intent.model_dump(mode="json"),
        )
    )


def _project_outcome_glue(
    projector: DecisionLedgerProjector,
    *,
    correlation_id: str,
    outcome,
) -> None:
    """test glue projection only, not automatic production emission."""
    projector.project_sync(
        EventEnvelope(
            event_type=EventType.OUTCOME.value,
            correlation_id=correlation_id,
            producer="tests.integration.wp_g01a_glue",
            schema_version="v1",
            payload=outcome.model_dump(mode="json"),
        )
    )


def test_it_g01a_paper_golden_chain_happy(tmp_path, monkeypatch):
    """G01A-PAPER-SPINE-HAPPY: auditable Golden Chain on one correlation_id.

    TRADE_INTENT / OUTCOME: test glue projection only, not automatic production
    emission. Replay is observation-only (not a PASS gate).
    """
    corr = new_correlation_id(prefix="g01a")
    ledger = make_ledger(tmp_path)
    intent = make_intent(correlation_id=corr)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    assert pipe.ledger_projector is not None
    projector = pipe.ledger_projector

    # --- Intent → Ledger (glue; not production emission) ---
    _project_trade_intent_glue(projector, correlation_id=corr, intent=intent)

    captured = _capture_execute_command(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    # --- Real Policy Spine → Verdict → OrderCommand → OMS ---
    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.risk_passed is True
    assert proposal.approval is not None

    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id=corr)
    assert order.success is True

    assert len(captured) == 1
    command = captured[0]
    assert isinstance(command, OrderCommand)

    verdict = pipe.last_policy_verdict
    assert verdict is not None
    assert verdict.allowed is True
    assert command.intent_id == intent.intent_id
    assert command.policy_verdict_ref == verdict.verdict_id
    assert command.correlation_id == corr

    assert_event_subsequence(
        pipe.spine_events,
        [
            EventType.RISK_PRE_PASSED.value,
            EventType.PORTFOLIO_SIZED.value,
            EventType.RISK_POST_PASSED.value,
            EventType.APPROVAL_APPROVED.value,
            EventType.POLICY_VERDICT_RECORDED.value,
            EventType.ORDER_COMMAND_ISSUED.value,
        ],
    )

    # OMS execution truth (not Ledger)
    assert repo.count_open_positions() == positions_before + 1

    # --- Outcome → Ledger (glue; not production emission) ---
    spine_outcome = to_outcome(build_outcome(corr, intent, order, regime="")).model_copy(
        update={
            "correlation_id": corr,
            "intent_id": intent.intent_id,
            "order_id": command.command_id,
        }
    )
    assert spine_outcome.correlation_id == corr
    assert spine_outcome.intent_id == intent.intent_id
    assert spine_outcome.order_id == command.command_id
    assert spine_outcome.success is not None or spine_outcome.pnl_pct is not None

    _project_outcome_glue(projector, correlation_id=corr, outcome=spine_outcome)

    # --- Decision Ledger = Golden audit chain SoT ---
    chain = ledger.get_chain(corr)
    stages = [row["stage"] for row in chain]
    assert "TRADE_INTENT" in stages
    assert "POLICY_VERDICT" in stages
    assert "ORDER_COMMAND" in stages
    assert "OUTCOME" in stages
    assert stages.index("POLICY_VERDICT") < stages.index("ORDER_COMMAND")
    assert stages.index("ORDER_COMMAND") < stages.index("OUTCOME")

    verdict_rows = [r for r in chain if r["stage"] == "POLICY_VERDICT"]
    command_rows = [r for r in chain if r["stage"] == "ORDER_COMMAND"]
    outcome_rows = [r for r in chain if r["stage"] == "OUTCOME"]
    assert verdict_rows[-1]["payload"].get("allowed") is True
    assert verdict_rows[-1]["payload"].get("verdict_id") == command.policy_verdict_ref

    # Obs-L1: do NOT assert ORDER_COMMAND.ref_id == command_id
    assert command_rows[-1]["payload"].get("command_id") == command.command_id
    assert command_rows[-1]["payload"].get("intent_id") == intent.intent_id

    assert outcome_rows[-1]["payload"].get("correlation_id") == corr
    assert outcome_rows[-1]["payload"].get("intent_id") == intent.intent_id
    assert outcome_rows[-1]["payload"].get("order_id") == command.command_id
