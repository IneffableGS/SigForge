from __future__ import annotations

from typing import Awaitable, Callable, Protocol, runtime_checkable

from sigforge.core.events.commands import CommandEnvelope, CommandResult
from sigforge.core.events.schema_registry import SchemaRegistry

CommandHandler = Callable[[CommandEnvelope], Awaitable[CommandResult]]


@runtime_checkable
class EventBusLike(Protocol):
    async def publish(self, event: object) -> None: ...


class InProcessCommandBus:
    """Process-local command dispatch. Commands are never EventStore facts."""

    def __init__(
        self,
        registry: SchemaRegistry | None = None,
        event_bus: EventBusLike | None = None,
    ) -> None:
        self._registry = registry
        self._event_bus = event_bus
        self._handlers: dict[str, CommandHandler] = {}
        self._idempotency: dict[str, CommandResult] = {}

    def register(self, command_type: str, handler: CommandHandler) -> None:
        self._handlers[command_type] = handler

    async def dispatch(self, command: CommandEnvelope) -> CommandResult:
        cached = self._idempotency.get(command.idempotency_key)
        if cached is not None:
            return cached

        if self._registry is not None:
            validation = self._registry.validate_command(command)
            if not validation.ok:
                result = CommandResult.rejected(
                    reason=validation.message or "schema validation failed"
                ).complete()
                self._idempotency[command.idempotency_key] = result
                return result

        handler = self._handlers.get(command.command_type)
        if handler is None:
            result = CommandResult.rejected(
                reason=f"unregistered command: {command.command_type}"
            ).complete()
            self._idempotency[command.idempotency_key] = result
            return result

        # Intentionally never publish/append the Command via event_bus.
        outcome = await handler(command)
        result = outcome.complete()
        self._idempotency[command.idempotency_key] = result
        return result
