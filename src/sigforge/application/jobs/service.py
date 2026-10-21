"""Async job service: submit persisted jobs and run their handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime

from sigforge.application.jobs.store import JobRecord, JobStore

JobHandler = Callable[[dict, Callable[[dict], None]], Awaitable[dict]]


class UnknownJobKind(ValueError):
    pass


class JobService:
    def __init__(
        self,
        store: JobStore,
        handlers: dict[str, JobHandler],
        clock: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._handlers = handlers
        self._clock = clock

    def submit(
        self, kind: str, params: dict, idempotency_key: str | None = None
    ) -> JobRecord:
        if kind not in self._handlers:
            raise UnknownJobKind(kind)
        return self._store.create(kind, params, idempotency_key, self._clock())

    async def run(self, job_id: str) -> JobRecord:
        record = self._store.get(job_id)
        if record is None:
            raise KeyError(job_id)
        if record.status != "queued":
            return record
        handler = self._handlers.get(record.kind)
        self._store.mark_running(job_id, self._clock())

        def emit(data: dict) -> None:
            self._store.append_event(job_id, data, self._clock())

        try:
            if handler is None:
                raise UnknownJobKind(record.kind)
            result = await handler(record.params, emit)
        except Exception as exc:  # noqa: BLE001 - failures are persisted, not raised
            self._store.fail(job_id, f"{type(exc).__name__}: {exc}", self._clock())
        else:
            self._store.complete(job_id, result, self._clock())
        final = self._store.get(job_id)
        assert final is not None
        return final
