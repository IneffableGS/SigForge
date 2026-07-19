import sqlite3

import pytest

from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector


def _envelope(
    *,
    event_type: str,
    event_id: str = "fixed-id",
    correlation_id: str = "c",
    payload: dict | None = None,
) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        correlation_id=correlation_id,
        producer="app",
        schema_version="v1",
        payload=payload or {"symbol": "BTCUSDT"},
        event_id=event_id,
    )


@pytest.mark.asyncio
async def test_projector_is_idempotent_on_event_id(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(event_type="trade_intent_submitted")

    assert (await proj.project(env)).status == "applied"
    assert (await proj.project(env)).status in {"skipped", "applied"}
    chain = ledger.get_chain("c")
    assert len([x for x in chain if x["stage"] in {"TRADE_INTENT", "INTENT"}]) == 1


@pytest.mark.asyncio
async def test_dual_publish_same_stage_is_skipped(tmp_path):
    """Legacy + past-tense map to the same stage; keep one row per (corr, stage)."""
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)

    first = await proj.project(
        _envelope(event_type="trade_intent", event_id="legacy-intent")
    )
    second = await proj.project(
        _envelope(event_type="trade_intent_submitted", event_id="spine-intent")
    )

    assert first.status == "applied"
    assert second.status == "skipped"
    chain = ledger.get_chain("c")
    assert len([x for x in chain if x["stage"] == "TRADE_INTENT"]) == 1


@pytest.mark.asyncio
async def test_unmapped_event_type_is_skipped(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(event_type="market_tick", event_id="unmapped-1")

    result = await proj.project(env)

    assert result.status == "skipped"
    assert ledger.get_chain("c") == []


@pytest.mark.asyncio
async def test_outcome_maps_to_outcome_stage(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(
        event_type="outcome_recorded",
        event_id="outcome-1",
        payload={"pnl": 1.0},
    )

    result = await proj.project(env)

    assert result.status == "applied"
    chain = ledger.get_chain("c")
    assert len(chain) == 1
    assert chain[0]["stage"] == "OUTCOME"
    assert chain[0]["payload"] == {"pnl": 1.0}


@pytest.mark.asyncio
async def test_prediction_published_maps_to_prediction(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(event_type="prediction_published", event_id="pred-1")

    result = await proj.project(env)

    assert result.status == "applied"
    assert ledger.get_chain("c")[0]["stage"] == "PREDICTION"


@pytest.mark.asyncio
async def test_order_command_ref_id_prefers_command_id(tmp_path):
    """WP-H2 / Obs-L1: ORDER_COMMAND ref_id is command_id, not intent_id."""
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(
        event_type="order_command_issued",
        event_id="cmd-1",
        payload={
            "intent_id": "intent-should-not-win",
            "command_id": "cmd-abc",
        },
    )

    result = await proj.project(env)

    assert result.status == "applied"
    row = ledger.get_chain("c")[0]
    assert row["stage"] == "ORDER_COMMAND"
    assert row["ref_id"] == "cmd-abc"
    assert row["payload"]["command_id"] == "cmd-abc"


@pytest.mark.asyncio
async def test_stage_aware_ref_ids_for_verdict_intent_outcome(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)

    assert (
        await proj.project(
            _envelope(
                event_type="trade_intent",
                event_id="i1",
                correlation_id="c1",
                payload={"intent_id": "intent-1", "symbol": "BTC/USDT"},
            )
        )
    ).status == "applied"
    assert (
        await proj.project(
            _envelope(
                event_type="policy_verdict_recorded",
                event_id="v1",
                correlation_id="c1",
                payload={
                    "intent_id": "intent-1",
                    "verdict_id": "verdict-1",
                    "allowed": True,
                },
            )
        )
    ).status == "applied"
    assert (
        await proj.project(
            _envelope(
                event_type="outcome",
                event_id="o1",
                correlation_id="c1",
                payload={
                    "outcome_id": "outcome-1",
                    "intent_id": "intent-1",
                    "order_id": "cmd-1",
                },
            )
        )
    ).status == "applied"

    by_stage = {r["stage"]: r for r in ledger.get_chain("c1")}
    assert by_stage["TRADE_INTENT"]["ref_id"] == "intent-1"
    assert by_stage["POLICY_VERDICT"]["ref_id"] == "verdict-1"
    assert by_stage["OUTCOME"]["ref_id"] == "outcome-1"


@pytest.mark.asyncio
async def test_legacy_db_without_event_id_migrates(tmp_path):
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE decision_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                correlation_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                ref_id TEXT,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO decision_ledger
                (correlation_id, stage, ref_id, payload, created_at)
            VALUES ('legacy', 'TRADE_INTENT', NULL, '{}', '2026-01-01T00:00:00+00:00')
            """
        )

    ledger = DecisionLedger(db_path)
    proj = DecisionLedgerProjector(ledger)
    env = _envelope(
        event_type="trade_intent",
        event_id="after-migrate",
        correlation_id="new",
    )

    result = await proj.project(env)

    assert result.status == "applied"
    cols = {
        row[1]
        for row in sqlite3.connect(db_path).execute("PRAGMA table_info(decision_ledger)")
    }
    assert "event_id" in cols
    assert len(ledger.get_chain("new")) == 1
    assert len(ledger.get_chain("legacy")) == 1
