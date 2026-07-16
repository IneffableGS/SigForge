"""Export, state-frozen replay, and hot→cold GC for Analysis Trace."""

from __future__ import annotations

import json
import sqlite3
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.observability.analysis_trace.export import export_trace
from sigforge.core.observability.analysis_trace.gc import gc_hot_traces
from sigforge.core.observability.analysis_trace.models import (
    SpanKind,
    SpanRecord,
    TierPolicy,
)
from sigforge.core.observability.analysis_trace.replay import replay_trace
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def _seed_trace(store: AnalysisTraceStore, trace_id: str = "t1") -> tuple[str, str]:
    store.start_trace(trace_id, symbol="BTC/USDT", profile="sigforge")
    promote = store.put_artifact(
        trace_id,
        media_type="application/json",
        data=b'{"decision":"long"}',
        tier_policy=TierPolicy.PROMOTE_TO_COLD,
    )
    hot_only = store.put_artifact(
        trace_id,
        media_type="application/json",
        data=b'{"steps":[1,2,3]}',
        tier_policy=TierPolicy.HOT_ONLY,
    )
    store.upsert_span(
        SpanRecord(
            span_id="s1",
            trace_id=trace_id,
            parent_span_id=None,
            kind=SpanKind.LAYER,
            name="l1",
            status="ok",
            started_at="2026-01-01T00:00:00+00:00",
            attrs={"bars_kept": 8},
            artifact_refs=[promote.artifact_id],
        )
    )
    store.upsert_span(
        SpanRecord(
            span_id="s2",
            trace_id=trace_id,
            parent_span_id="s1",
            kind=SpanKind.CALC,
            name="rule:ma",
            status="ok",
            started_at="2026-01-01T00:00:01+00:00",
            artifact_refs=[hot_only.artifact_id],
        )
    )
    store.finalize_trace(
        trace_id,
        status="ok",
        decision_summary={"action": "long", "regime": "trend"},
    )
    return promote.artifact_id, hot_only.artifact_id


def _force_ended_at(store: AnalysisTraceStore, trace_id: str, ended_at: str) -> None:
    with sqlite3.connect(store._db_path) as conn:
        conn.execute(
            "UPDATE analysis_traces SET ended_at = ? WHERE trace_id = ?",
            (ended_at, trace_id),
        )


def test_export_replay_roundtrip(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path / "data")
    promote_id, hot_only_id = _seed_trace(store)

    out = export_trace(store, "t1", tmp_path / "out")
    assert out == tmp_path / "out"
    assert (out / "manifest.json").is_file()
    assert (out / "spans.jsonl").is_file()
    assert (out / "artifacts" / promote_id).is_file()
    assert (out / "artifacts" / hot_only_id).is_file()

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["trace_id"] == "t1"
    assert manifest["symbol"] == "BTC/USDT"
    assert manifest["decision_summary"]["action"] == "long"

    span_lines = (out / "spans.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(span_lines) == 2
    assert json.loads(span_lines[0])["name"] == "l1"

    events = replay_trace(store, "t1")
    assert len(events) == 2
    assert events[0]["span"]["name"] == "l1"
    assert events[0]["span"]["span_id"] == "s1"
    assert events[1]["span"]["name"] == "rule:ma"
    assert "artifact_missing" not in events[0] or events[0].get("artifact_missing") is not True
    assert any(a.get("artifact_id") == promote_id for a in events[0].get("artifacts", []))
    assert any(a.get("artifact_id") == hot_only_id for a in events[1].get("artifacts", []))


def test_gc_moves_to_cold_and_replay_hydrates(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path / "data")
    promote_id, hot_only_id = _seed_trace(store)
    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    _force_ended_at(store, "t1", old)

    dry = gc_hot_traces(store, retention_days=7, dry_run=True)
    assert dry == ["t1"]
    assert store.get_trace("t1").storage_tier == "hot"

    gced = gc_hot_traces(store, retention_days=7, dry_run=False)
    assert gced == ["t1"]

    tr = store.get_trace("t1")
    assert tr is not None
    assert tr.storage_tier == "cold"
    assert tr.archive_path is not None
    assert tr.decision_summary["action"] == "long"

    archive = store._root / tr.archive_path
    assert archive.is_file()
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "spans.jsonl" in names
        assert f"artifacts/{promote_id}" in names
        assert f"artifacts/{hot_only_id}" not in names

    hot_promote = store._root / f"traces/t1/{promote_id}.json"
    hot_only_path = store._root / f"traces/t1/{hot_only_id}.json"
    assert not hot_promote.is_file()
    assert not hot_only_path.is_file()

    events = replay_trace(store, "t1")
    assert len(events) == 2
    assert events[0]["span"]["name"] == "l1"
    promote_arts = events[0].get("artifacts") or []
    assert any(a.get("artifact_id") == promote_id for a in promote_arts)
    assert promote_arts[0].get("data") == b'{"decision":"long"}' or any(
        (a.get("data") == b'{"decision":"long"}' or a.get("bytes") == b'{"decision":"long"}')
        for a in promote_arts
    )

    calc_event = events[1]
    assert calc_event["span"]["name"] == "rule:ma"
    assert calc_event.get("artifact_missing") is True

    out = export_trace(store, "t1", tmp_path / "cold_export")
    assert (out / "manifest.json").is_file()
    assert (out / "artifacts" / promote_id).is_file()
    assert (out / "artifacts" / promote_id).read_bytes() == b'{"decision":"long"}'
    assert not (out / "artifacts" / hot_only_id).is_file()


def test_gc_skips_when_promote_artifact_missing(tmp_path: Path):
    """Missing promote_to_cold file must not cold-promote or wipe hot files."""
    store = AnalysisTraceStore(tmp_path / "data")
    promote_id, hot_only_id = _seed_trace(store, trace_id="t_missing")
    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    _force_ended_at(store, "t_missing", old)

    hot_promote = store._root / f"traces/t_missing/{promote_id}.json"
    hot_only_path = store._root / f"traces/t_missing/{hot_only_id}.json"
    assert hot_promote.is_file()
    hot_promote.unlink()

    gced = gc_hot_traces(store, retention_days=7, dry_run=False)
    assert "t_missing" not in gced

    tr = store.get_trace("t_missing")
    assert tr is not None
    assert tr.storage_tier == "hot"
    assert tr.archive_path is None

    archive = store._root / "traces/archive/t_missing.bundle"
    assert not archive.is_file()

    assert hot_only_path.is_file()
    assert hot_only_path.read_bytes() == b'{"steps":[1,2,3]}'
