from __future__ import annotations

import pytest

from sigforge.core.events.command_bus import InProcessCommandBus
from sigforge.core.events.commands import CommandEnvelope, CommandResult, CommandStatus
from sigforge.core.events.schema_registry import SchemaRegistry


@pytest.mark.asyncio
async def test_idempotency_key_suppresses_duplicate_side_effects():
    calls = {"n": 0}
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        calls["n"] += 1
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    cmd = CommandEnvelope(
        command_type="SubmitTradeIntent",
        idempotency_key="same-key",
        issuer="test",
        correlation_id="c",
        schema_version="v1",
        payload={},
    )
    await cbus.dispatch(cmd)
    await cbus.dispatch(cmd.model_copy(update={"command_id": "other-id"}))
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_unregistered_handler_rejected_without_side_effects():
    calls = {"n": 0}
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        calls["n"] += 1
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    result = await cbus.dispatch(
        CommandEnvelope(
            command_type="UnknownCommand",
            idempotency_key="k-unknown",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert result.ok is False
    assert result.status in (CommandStatus.REJECTED, CommandStatus.COMPLETED)
    assert calls["n"] == 0


@pytest.mark.asyncio
async def test_validate_fail_rejected_without_handler():
    calls = {"n": 0}
    reg = SchemaRegistry()
    # registered as event, not command → validate_command fails
    reg.register("SubmitTradeIntent", kind="event", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        calls["n"] += 1
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    result = await cbus.dispatch(
        CommandEnvelope(
            command_type="SubmitTradeIntent",
            idempotency_key="k-bad-schema",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert result.ok is False
    assert result.status in (CommandStatus.REJECTED, CommandStatus.COMPLETED)
    assert calls["n"] == 0


@pytest.mark.asyncio
async def test_dispatch_returns_completed_after_accepted():
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    result = await cbus.dispatch(
        CommandEnvelope(
            command_type="SubmitTradeIntent",
            idempotency_key="k-ok",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert result.ok is True
    assert result.status == CommandStatus.COMPLETED


@pytest.mark.asyncio
async def test_dispatch_returns_completed_after_rejected():
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        return CommandResult.rejected(reason="business rule")

    cbus.register("SubmitTradeIntent", handler)
    result = await cbus.dispatch(
        CommandEnvelope(
            command_type="SubmitTradeIntent",
            idempotency_key="k-rej",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert result.ok is False
    assert result.status == CommandStatus.COMPLETED
    assert result.reason == "business rule"


@pytest.mark.asyncio
async def test_idempotent_dispatch_returns_cached_completed_result():
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg)

    async def handler(cmd):
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    cmd = CommandEnvelope(
        command_type="SubmitTradeIntent",
        idempotency_key="cache-key",
        issuer="test",
        correlation_id="c",
        schema_version="v1",
        payload={},
    )
    first = await cbus.dispatch(cmd)
    second = await cbus.dispatch(cmd.model_copy(update={"command_id": "other-id"}))
    assert first.status == CommandStatus.COMPLETED
    assert second.status == CommandStatus.COMPLETED
    assert first.ok is True
    assert second.ok is True
