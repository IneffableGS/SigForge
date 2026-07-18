from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

Compat = Literal["backward", "forward", "none"]
Kind = Literal["event", "command"]
SchemaRef = Any


class SchemaValidationError(Exception):
    """Raised when strict registry validation rejects an envelope."""


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    message: str | None = None


@dataclass(frozen=True)
class SchemaRegistration:
    type: str
    kind: Kind
    version: str
    schema: SchemaRef | None
    compatibility: Compat


@runtime_checkable
class CommandEnvelopeLike(Protocol):
    command_type: str
    schema_version: str


class SchemaRegistry:
    """Type+version registration table for Event/Command envelopes (M2 v0)."""

    def __init__(self) -> None:
        self._regs: dict[tuple[str, str], SchemaRegistration] = {}

    def register(
        self,
        type: str,
        *,
        kind: Kind,
        version: str,
        schema: SchemaRef | None = None,
        compatibility: Compat,
    ) -> None:
        self._regs[(type, version)] = SchemaRegistration(
            type=type,
            kind=kind,
            version=version,
            schema=schema,
            compatibility=compatibility,
        )

    def get(self, type: str, version: str | None = None) -> SchemaRegistration:
        if version is not None:
            key = (type, version)
            if key not in self._regs:
                raise KeyError(f"schema not registered: {type}@{version}")
            return self._regs[key]
        versions = self.list_versions(type)
        if not versions:
            raise KeyError(f"schema not registered: {type}")
        return self._regs[(type, versions[-1])]

    def list_versions(self, type: str) -> list[str]:
        return [v for (t, v) in self._regs if t == type]

    def validate_event(self, env: Any) -> ValidationResult:
        return self._validate(env.event_type, env.schema_version, kind="event")

    def validate_command(self, env: CommandEnvelopeLike) -> ValidationResult:
        return self._validate(env.command_type, env.schema_version, kind="command")

    def _validate(self, type_name: str, version: str, *, kind: Kind) -> ValidationResult:
        reg = self._regs.get((type_name, version))
        if reg is None or reg.kind != kind:
            return ValidationResult(
                ok=False,
                message=f"unregistered {kind}: {type_name}@{version}",
            )
        return ValidationResult(ok=True)
