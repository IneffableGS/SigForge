from __future__ import annotations

import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.command_bus import InProcessCommandBus
from sigforge.core.events.commands import CommandEnvelope, CommandResult
from sigforge.core.events.schema_registry import SchemaRegistry
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.mark.asyncio
async def test_command_not_appended_to_event_store(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    bus = InProcessEventBus(store=store)
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg, event_bus=bus)

    async def handler(cmd):
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    await cbus.dispatch(
        CommandEnvelope(
            command_type="SubmitTradeIntent",
            idempotency_key="k1",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert await store.by_trace("c") == []
