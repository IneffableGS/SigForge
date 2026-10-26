"""WP-G01-B-0: harness validation only — NOT G01-B Golden gate.

Verifies Application wiring for Intent/Outcome Store+Ledger without glue
and without forging Bus TRADE_INTENT/OUTCOME in the test body.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.integration.g01b_harness import (
    build_g01b_harness,
    confirm_via_application,
    ledger_stages,
    publish_intent_via_analyze,
    store_events,
)
from tests.integration.spine_fixtures import make_intent

pytestmark = pytest.mark.m1_m5_integration


def test_g01b0_harness_source_bans_glue_and_bus_forge():
    """Harness module must not contain glue helpers or direct Intent/Outcome bus forge."""
    harness_path = Path(__file__).resolve().parent / "g01b_harness.py"
    source = harness_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    banned_names = {
        "_project_trade_intent_glue",
        "_project_outcome_glue",
        "project_sync",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in banned_names:
            pytest.fail(f"g01b_harness.py must not use {node.id!r}")
        if isinstance(node, ast.Attribute) and node.attr in banned_names:
            pytest.fail(f"g01b_harness.py must not use .{node.attr}")

    # Direct bus.publish of Intent/Outcome is forbidden in harness source.
    assert "EventType.TRADE_INTENT" not in source
    assert "EventType.OUTCOME" not in source
    assert "bus.publish" not in source
    assert "AnalyzeService" in source
    assert "_publish_trade_intent" in source


@pytest.mark.asyncio
async def test_g01b0_correlation_aligned_and_intent_in_store_ledger(tmp_path):
    harness = build_g01b_harness(tmp_path)
    corr = harness.correlation_id
    intent = make_intent(correlation_id=corr)

    published = await publish_intent_via_analyze(harness, intent)
    assert published.correlation_id == corr

    intent_rows = await store_events(harness, event_types=("trade_intent",))
    assert len(intent_rows) >= 1
    assert all(row.correlation_id == corr for row in intent_rows)
    assert intent_rows[0].payload.get("intent_id") == published.intent_id
    assert intent_rows[0].payload.get("correlation_id") == corr

    stages = ledger_stages(harness)
    assert "TRADE_INTENT" in stages
    chain = harness.app.decision_ledger.get_chain(corr)
    assert all(row["correlation_id"] == corr for row in chain)

    # Handler propose ran on Bus delivery (real Application path)
    handler = harness.app.intent_handler
    assert handler is not None
    assert handler.last_proposal is not None
    assert handler.last_trace_id == corr
    assert handler.last_proposal.risk_passed is True
    assert handler.last_proposal.approval is not None


@pytest.mark.asyncio
async def test_g01b0_confirm_outcome_in_store_ledger(tmp_path):
    harness = build_g01b_harness(tmp_path)
    corr = harness.correlation_id

    await publish_intent_via_analyze(harness)
    proposal = harness.app.intent_handler.last_proposal
    assert proposal is not None and proposal.approval is not None

    order = await confirm_via_application(harness, proposal.approval.approval_id)
    assert order.success is True
    assert order.order_id is not None

    outcome_rows = await store_events(harness, event_types=("outcome",))
    assert len(outcome_rows) >= 1
    assert all(row.correlation_id == corr for row in outcome_rows)
    assert outcome_rows[0].payload.get("order_id") == order.order_id
    assert outcome_rows[0].payload.get("intent_id") is not None

    stages = ledger_stages(harness)
    assert "TRADE_INTENT" in stages
    assert "OUTCOME" in stages
    assert stages.index("TRADE_INTENT") < stages.index("OUTCOME")

    chain = harness.app.decision_ledger.get_chain(corr)
    assert all(row["correlation_id"] == corr for row in chain)
