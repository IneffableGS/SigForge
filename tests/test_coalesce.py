import asyncio

import pytest

from sigforge.layer1_data.coalesce import InFlightCoalescer


@pytest.mark.asyncio
async def test_coalescer_runs_factory_once_for_concurrent_waiters():
    c = InFlightCoalescer()
    calls = 0

    async def factory():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return "ok"

    r1, r2 = await asyncio.gather(c.do("k", factory), c.do("k", factory))
    assert r1 == "ok" and r2 == "ok"
    assert calls == 1


@pytest.mark.asyncio
async def test_coalescer_reports_leader_vs_follower():
    c = InFlightCoalescer()
    order: list[bool] = []

    async def factory():
        await asyncio.sleep(0.05)
        return 1

    async def one():
        val, coalesced = await c.do_with_meta("k", factory)
        order.append(coalesced)
        return val

    await asyncio.gather(one(), one())
    assert order.count(False) == 1
    assert order.count(True) == 1


@pytest.mark.asyncio
async def test_coalescer_propagates_error_to_all():
    c = InFlightCoalescer()

    async def factory():
        await asyncio.sleep(0.01)
        raise RuntimeError("boom")

    results = await asyncio.gather(
        c.do("k", factory), c.do("k", factory), return_exceptions=True
    )
    assert all(isinstance(r, RuntimeError) for r in results)
