"""ReplayEngine — read-only Decision Flow narrative assembly (C-M5-15/16/19).

Does not produce domain events, mutate EventStore/Ledger/OMS, or call CommandBus.
"""

from __future__ import annotations

from typing import Protocol

from sigforge.persistence.event_store import EventQuery
from sigforge.persistence.replay.assembler import assemble_narrative
from sigforge.persistence.replay.types import ReplayNarrative, ReplayRequest


class _EventStoreReader(Protocol):
    async def read(self, query: EventQuery): ...


class _LedgerReader(Protocol):
    def get_chain(self, correlation_id: str) -> list[dict]: ...


class ReplayEngine:
    """Fact interpreter only — Narrative ≠ Decision; ≠ Simulation."""

    def __init__(
        self,
        event_store: _EventStoreReader,
        *,
        ledger: _LedgerReader | None = None,
    ) -> None:
        self._store = event_store
        self._ledger = ledger

    async def replay(self, request: ReplayRequest) -> ReplayNarrative:
        time_range = None
        if request.from_occurred_at is not None and request.to_occurred_at is not None:
            time_range = (request.from_occurred_at, request.to_occurred_at)
        event_types = tuple(request.event_types) if request.event_types else None
        envelopes = await self._store.read(
            EventQuery(
                correlation_id=request.correlation_id,
                time_range=time_range,
                event_types=event_types,
            )
        )
        ledger_view = None
        if request.include_ledger_view and self._ledger is not None:
            # read-only view — never write back
            ledger_view = list(self._ledger.get_chain(request.correlation_id))
        return assemble_narrative(envelopes, request, ledger_view=ledger_view)
