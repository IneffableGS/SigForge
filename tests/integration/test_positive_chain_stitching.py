"""WP-IT.3: positive segment stitching (Paper/Test; ≠ live readiness).

Integration Glue Test — not a production closed loop and not IT-G01 Golden Chain.

TRADE_INTENT / OUTCOME stages are injected through existing projection helpers
for integration stitching; this does not represent automatic production emission.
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
    """Integration glue: project TRADE_INTENT via existing EventType + projector.

    Does not imply ExecutionPipeline automatically emits trade_intent events.
    """
    projector.project_sync(
        EventEnvelope(
            event_type=EventType.TRADE_INTENT.value,
            correlation_id=correlation_id,
            producer="tests.integration.wp_it3_glue",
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
    """Integration glue: project OUTCOME via existing EventType + projector.

    Does not imply ExecutionPipeline automatically emits outcome events.
    """
    projector.project_sync(
        EventEnvelope(
            event_type=EventType.OUTCOME.value,
            correlation_id=correlation_id,
            producer="tests.integration.wp_it3_glue",
            schema_version="v1",
            payload=outcome.model_dump(mode="json"),
        )
    )


def test_it_p_positive_segments_stitched(tmp_path, monkeypatch):
    """
    TRADE_INTENT / OUTCOME stages are injected through existing projection
    helpers for integration stitching; this does not represent automatic
    production emission.
    """
    corr = new_correlation_id(prefix="it3")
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

    # --- Intent ledger glue (production Pipeline does not emit TRADE_INTENT) ---
    _project_trade_intent_glue(projector, correlation_id=corr, intent=intent)

    captured = _capture_execute_command(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    # --- Real Policy → OrderCommand → OMS path ---
    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.risk_passed is True
    assert proposal.approval is not None

    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id=corr)
    assert order.success is True

    assert len(captured) == 1
    command = captured[0]
    assert isinstance(command, OrderCommand)
    assert command.intent_id == intent.intent_id
    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.allowed is True
    assert command.policy_verdict_ref == pipe.last_policy_verdict.verdict_id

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

    # OMS truth (light): real execute_command once + paper position change
    assert repo.count_open_positions() == positions_before + 1

    chain_mid = ledger.get_chain(corr)
    stages_mid = [row["stage"] for row in chain_mid]
    assert "POLICY_VERDICT" in stages_mid
    assert "ORDER_COMMAND" in stages_mid
    command_rows = [r for r in chain_mid if r["stage"] == "ORDER_COMMAND"]
    assert command_rows
    assert (
        command_rows[-1]["payload"].get("command_id") == command.command_id
        or command_rows[-1].get("ref_id") == command.command_id
    )

    # --- Outcome glue (production Pipeline does not auto-emit Outcome) ---
    trade_outcome = build_outcome(corr, intent, order, regime="")
    spine_outcome = to_outcome(trade_outcome).model_copy(
        update={
            "intent_id": intent.intent_id,
            # Glue association for stitching: link Outcome to authorized command id.
            "order_id": command.command_id,
            "correlation_id": corr,
        }
    )
    assert spine_outcome.correlation_id == corr
    assert spine_outcome.intent_id == intent.intent_id
    assert spine_outcome.order_id == command.command_id
    # Presence only — not PnL / strategy quality.
    assert spine_outcome.success is not None or spine_outcome.pnl_pct is not None

    _project_outcome_glue(projector, correlation_id=corr, outcome=spine_outcome)

    chain = ledger.get_chain(corr)
    stages = {row["stage"] for row in chain}
    assert "TRADE_INTENT" in stages
    assert "POLICY_VERDICT" in stages
    assert "ORDER_COMMAND" in stages
    assert "OUTCOME" in stages

    outcome_rows = [r for r in chain if r["stage"] == "OUTCOME"]
    assert outcome_rows
    assert outcome_rows[-1]["payload"].get("correlation_id") == corr
    assert outcome_rows[-1]["payload"].get("intent_id") == intent.intent_id
    assert outcome_rows[-1]["payload"].get("order_id") == command.command_id
