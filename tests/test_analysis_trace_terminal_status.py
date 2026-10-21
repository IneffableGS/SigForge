"""Every analysis trace must end in a truthful terminal status.

Regressions:
- analyze-all cancels symbols that exceed the time budget; CancelledError is
  not an Exception, so the trace was finalized as "ok" with an empty summary.
- a process killed mid-analysis never reaches finalize; its trace stayed
  "running" forever (and GC skips traces without ended_at).
"""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def _age_trace(root, trace_id: str, hours: float) -> None:
    started = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    with sqlite3.connect(root / "analysis_traces.db") as conn:
        conn.execute("UPDATE analysis_traces SET started_at = ? WHERE trace_id = ?", (started, trace_id))


def test_abandon_stale_running_only_touches_old_running_traces(tmp_path):
    store = AnalysisTraceStore(tmp_path)
    for tid in ("orphan", "recent", "done"):
        store.start_trace(tid, symbol="BTC/USDT")
    store.finalize_trace("done", status="ok", decision_summary={"action": "hold"})
    _age_trace(tmp_path, "orphan", hours=3)
    _age_trace(tmp_path, "done", hours=3)

    assert store.abandon_stale_running(older_than=timedelta(hours=1)) == ["orphan"]

    orphan = store.get_trace("orphan")
    assert orphan.status == "abandoned"
    assert orphan.ended_at is not None
    assert store.get_trace("recent").status == "running"
    done = store.get_trace("done")
    assert done.status == "ok"
    assert done.decision_summary == {"action": "hold"}
    assert store.abandon_stale_running(older_than=timedelta(hours=1)) == []


@pytest.fixture
def traced_app(tmp_path, monkeypatch):
    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    at = app.settings.observability.analysis_trace.model_copy(
        update={"enabled": True, "data_root": str(tmp_path)},
    )
    observability = app.settings.observability.model_copy(update={"analysis_trace": at})
    monkeypatch.setattr(app, "settings", app.settings.model_copy(update={"observability": observability}))
    return app


@pytest.mark.asyncio
async def test_cancelled_analyze_is_not_recorded_as_ok(traced_app, tmp_path, monkeypatch):
    entered = asyncio.Event()

    async def hang(*args, **kwargs):
        entered.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(traced_app.forecast_engine, "forecast", hang)
    task = asyncio.create_task(AnalyzeService(traced_app).analyze("BTC/USDT", trace_id="t-cancel"))
    await asyncio.wait_for(entered.wait(), timeout=30)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    trace = AnalysisTraceStore(tmp_path).get_trace("t-cancel")
    assert trace.status == "cancelled"
    assert trace.ended_at is not None


@pytest.mark.asyncio
async def test_analyze_start_reaps_orphaned_running_traces(traced_app, tmp_path):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("killed-process", symbol="BTC/USDT")
    _age_trace(tmp_path, "killed-process", hours=5)

    result = await AnalyzeService(traced_app).analyze("BTC/USDT")

    assert store.get_trace("killed-process").status == "abandoned"
    assert store.get_trace(result.trace_id).status in {"ok", "partial"}
