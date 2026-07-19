"""WP-G01-B-1: Paper Production Event Golden (G01-B-Ledger v0).

Happy Path (no Intent/Outcome glue):
  AnalyzeService Intent publish → Bus/EventStore → Handler.propose
  → confirm_and_ensure_outcome → OMS → Outcome Store/Ledger

NOT FullStore. NOT Replay PASS. NOT live trading readiness.
NOT G01-A (G01-A may still use glue).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from sigforge.contracts.order_command import OrderCommand
from sigforge.core.events.catalog import EventType
from tests.integration.flags import ACCEPTANCE_NOT_LIVE_READY
from tests.integration.g01b_harness import (
    build_g01b_harness,
    confirm_via_application,
    ledger_stages,
    publish_intent_via_analyze,
    store_events,
)
from tests.integration.spine_fixtures import (
    assert_event_subsequence,
    make_intent,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration


def _capture_execute_command(pipeline, monkeypatch) -> list[OrderCommand]:
    captured: list[OrderCommand] = []
    original = pipeline.oms.execute_command

    def _wrapped(command, *args, **kwargs):
        captured.append(command)
        return original(command, *args, **kwargs)

    monkeypatch.setattr(pipeline.oms, "execute_command", _wrapped)
    return captured


def test_g01b_golden_source_bans_glue_and_bus_forge():
    """Golden module must not use Intent/Outcome glue or forge Bus Intent/Outcome."""
    path = Path(__file__).resolve()
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    banned = {
        "_project_trade_intent_glue",
        "_project_outcome_glue",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in banned:
            pytest.fail(f"G01-B Golden must not use {node.id!r}")
        if isinstance(node, ast.Attribute) and node.attr in banned:
            pytest.fail(f"G01-B Golden must not use .{node.attr}")

    # No Call to *.bus.publish(...) / bus.publish(...) in this Golden module.
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "publish":
            value = func.value
            if isinstance(value, ast.Name) and value.id == "bus":
                pytest.fail("G01-B Golden must not call bus.publish(...)")
            if isinstance(value, ast.Attribute) and value.attr == "bus":
                pytest.fail("G01-B Golden must not call *.bus.publish(...)")
    assert "publish_intent_via_analyze" in source
    assert "confirm_via_application" in source
    assert "NOT live" in ACCEPTANCE_NOT_LIVE_READY or "NOT production" in ACCEPTANCE_NOT_LIVE_READY


@pytest.mark.asyncio
async def test_it_g01b_paper_production_event_golden_happy(tmp_path, monkeypatch):
    """G01B-PAPER-LEDGER-V0-HAPPY: Production Event Golden without glue.

    EventStore: Intent + Outcome only (v0). Policy/Command may be sync→Ledger.
    Replay is NOT a PASS gate.
    """
    assert "NOT production live trading readiness" in ACCEPTANCE_NOT_LIVE_READY

    corr = new_correlation_id(prefix="g01b")
    harness = build_g01b_harness(tmp_path, correlation_id=corr)
    app = harness.app
    pipe = app.pipeline
    assert pipe is not None
    repo = app.repository
    assert repo is not None

    intent = make_intent(correlation_id=corr)
    captured = _capture_execute_command(pipe, monkeypatch)
    positions_before = repo.count_open_positions()

    # --- 1) AnalyzeService Intent publish (real surface; Handler.propose side effect) ---
    published = await publish_intent_via_analyze(harness, intent)
    assert published.correlation_id == corr

    handler = app.intent_handler
    assert handler is not None
    assert handler.last_trace_id == corr
    assert handler.last_proposal is not None
    assert handler.last_proposal.risk_passed is True
    assert handler.last_proposal.approval is not None

    # --- 2) confirm → OMS → Outcome (Application) ---
    order = await confirm_via_application(
        harness, handler.last_proposal.approval.approval_id
    )
    assert order.success is True
    assert order.order_id is not None

    # --- 4) OMS single execution ---
    assert len(captured) == 1
    command = captured[0]
    assert isinstance(command, OrderCommand)
    assert repo.count_open_positions() == positions_before + 1

    # --- 3) PolicyVerdict → OrderCommand ---
    verdict = pipe.last_policy_verdict
    assert verdict is not None
    assert verdict.allowed is True
    assert command.intent_id == published.intent_id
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

    # --- 5) EventStore Intent/Outcome reconciliation ---
    intent_rows = await store_events(harness, event_types=("trade_intent",))
    outcome_rows = await store_events(harness, event_types=("outcome",))
    assert len(intent_rows) >= 1
    assert len(outcome_rows) >= 1
    assert all(row.correlation_id == corr for row in intent_rows)
    assert all(row.correlation_id == corr for row in outcome_rows)
    assert intent_rows[0].payload.get("intent_id") == published.intent_id
    assert intent_rows[0].payload.get("correlation_id") == corr
    assert outcome_rows[0].payload.get("intent_id") == published.intent_id
    assert outcome_rows[0].payload.get("order_id") == order.order_id
    assert outcome_rows[0].payload.get("correlation_id") == corr

    # --- 1+2) Ledger correlation + stage order (SoT audit chain) ---
    chain = app.decision_ledger.get_chain(corr)
    assert all(row["correlation_id"] == corr for row in chain)
    stages = ledger_stages(harness)
    assert "TRADE_INTENT" in stages
    assert "POLICY_VERDICT" in stages
    assert "ORDER_COMMAND" in stages
    assert "OUTCOME" in stages
    assert stages.index("TRADE_INTENT") < stages.index("POLICY_VERDICT")
    assert stages.index("POLICY_VERDICT") < stages.index("ORDER_COMMAND")
    assert stages.index("ORDER_COMMAND") < stages.index("OUTCOME")

    verdict_rows = [r for r in chain if r["stage"] == "POLICY_VERDICT"]
    command_rows = [r for r in chain if r["stage"] == "ORDER_COMMAND"]
    outcome_ledger = [r for r in chain if r["stage"] == "OUTCOME"]
    assert verdict_rows[-1]["payload"].get("allowed") is True
    assert verdict_rows[-1]["payload"].get("verdict_id") == command.policy_verdict_ref
    # Obs-L1: do NOT assert ORDER_COMMAND.ref_id == command_id
    assert command_rows[-1]["payload"].get("command_id") == command.command_id
    assert command_rows[-1]["payload"].get("intent_id") == published.intent_id
    # Production Outcome uses OrderResult.order_id (not command_id)
    assert outcome_ledger[-1]["payload"].get("correlation_id") == corr
    assert outcome_ledger[-1]["payload"].get("intent_id") == published.intent_id
    assert outcome_ledger[-1]["payload"].get("order_id") == order.order_id
