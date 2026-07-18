from __future__ import annotations

from dataclasses import dataclass

from sigforge.core.events.envelope import EventEnvelope
from sigforge.core.events.schema_registry import SchemaRegistry


@dataclass
class _CommandStub:
    command_type: str
    schema_version: str


def test_validate_event_rejects_unregistered_type():
    reg = SchemaRegistry()
    env = EventEnvelope(
        event_type="not_registered_xyz",
        correlation_id="c",
        producer="t",
        schema_version="v1",
        payload={},
    )
    result = reg.validate_event(env)
    assert result.ok is False


def test_register_and_validate_ok():
    reg = SchemaRegistry()
    reg.register("outcome_recorded", kind="event", version="v1", compatibility="backward")
    env = EventEnvelope(
        event_type="outcome_recorded",
        correlation_id="c",
        producer="t",
        schema_version="v1",
        payload={"success": True},
    )
    assert reg.validate_event(env).ok is True


def test_list_versions_after_register():
    reg = SchemaRegistry()
    reg.register("outcome_recorded", kind="event", version="v1", compatibility="backward")
    versions = reg.list_versions("outcome_recorded")
    assert "v1" in versions


def test_get_returns_registration():
    reg = SchemaRegistry()
    reg.register(
        "outcome_recorded",
        kind="event",
        version="v1",
        schema=None,
        compatibility="backward",
    )
    regn = reg.get("outcome_recorded", "v1")
    assert regn.kind == "event"
    assert regn.version == "v1"
    assert regn.compatibility == "backward"


def test_validate_event_rejects_wrong_version():
    reg = SchemaRegistry()
    reg.register("outcome_recorded", kind="event", version="v1", compatibility="none")
    env = EventEnvelope(
        event_type="outcome_recorded",
        correlation_id="c",
        producer="t",
        schema_version="v2",
        payload={},
    )
    assert reg.validate_event(env).ok is False


def test_validate_command_rejects_unregistered():
    reg = SchemaRegistry()
    cmd = _CommandStub(command_type="place_order", schema_version="v1")
    assert reg.validate_command(cmd).ok is False


def test_validate_command_ok_after_register():
    reg = SchemaRegistry()
    reg.register("place_order", kind="command", version="v1", compatibility="forward")
    cmd = _CommandStub(command_type="place_order", schema_version="v1")
    assert reg.validate_command(cmd).ok is True


def test_register_accepts_optional_schema_none():
    reg = SchemaRegistry()
    reg.register(
        "outcome_recorded",
        kind="event",
        version="v1",
        schema=None,
        compatibility="backward",
    )
    regn = reg.get("outcome_recorded", "v1")
    assert regn.schema is None
    assert regn.compatibility == "backward"
