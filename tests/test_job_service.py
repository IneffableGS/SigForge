import asyncio
from datetime import datetime, timezone

import pytest

from sigforge.application.jobs import JobService, JobStore, UnknownJobKind

T0 = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)


def _svc(tmp_path, handlers):
    store = JobStore(tmp_path / "jobs.db")
    return JobService(store, handlers, lambda: T0), store


def test_unknown_kind(tmp_path):
    svc, _ = _svc(tmp_path, {})
    with pytest.raises(UnknownJobKind):
        svc.submit("x", {})


def test_run_success_and_once(tmp_path):
    calls = []

    async def h(params, emit):
        calls.append(1)
        for i in range(3):
            emit({"i": i})
        return {"n": 3}

    svc, store = _svc(tmp_path, {"k": h})
    job = svc.submit("k", {})
    rec = asyncio.run(svc.run(job.job_id))
    assert rec.status == "completed" and rec.result == {"n": 3}
    assert len(store.events(job.job_id, 0)) == 3
    asyncio.run(svc.run(job.job_id))
    assert len(calls) == 1


def test_run_failure(tmp_path):
    async def h(params, emit):
        raise RuntimeError("boom")

    svc, _ = _svc(tmp_path, {"k": h})
    rec = asyncio.run(svc.run(svc.submit("k", {}).job_id))
    assert rec.status == "failed" and rec.error == "RuntimeError: boom"


def test_cancelled_handler_fails_the_job_and_reraises(tmp_path):
    started = asyncio.Event()

    async def h(params, emit):
        started.set()
        await asyncio.Event().wait()
        return {}

    svc, store = _svc(tmp_path, {"k": h})
    job = svc.submit("k", {})

    async def main():
        task = asyncio.create_task(svc.run(job.job_id))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    rec = store.get(job.job_id)
    assert rec.status == "failed"
    assert rec.error == "CancelledError: "
    assert rec.finished_at == T0


def test_unserializable_result_fails_the_job(tmp_path):
    async def h(params, emit):
        return {"when": object()}

    svc, _ = _svc(tmp_path, {"k": h})
    rec = asyncio.run(svc.run(svc.submit("k", {}).job_id))
    assert rec.status == "failed"
    assert rec.error.startswith("TypeError: ")
    assert rec.result is None


def test_nan_result_fails_the_job(tmp_path):
    # A NaN stored as a result would break every later read of the jobs endpoints.
    async def h(params, emit):
        return {"x": float("nan")}

    svc, store = _svc(tmp_path, {"k": h})
    job = svc.submit("k", {})
    rec = asyncio.run(svc.run(job.job_id))
    assert rec.status == "failed"
    assert rec.error.startswith("ValueError: ")
    assert rec.result is None
    assert store.list_recent()[0].status == "failed"


def test_non_dict_result_fails_the_job(tmp_path):
    async def h(params, emit):
        return [1, 2]

    svc, _ = _svc(tmp_path, {"k": h})
    rec = asyncio.run(svc.run(svc.submit("k", {}).job_id))
    assert rec.status == "failed"
    assert rec.error == "TypeError: job handler must return a dict, got list"


def test_run_unknown_job_id_raises_key_error(tmp_path):
    svc, _ = _svc(tmp_path, {})
    with pytest.raises(KeyError):
        asyncio.run(svc.run("missing"))
