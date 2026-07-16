from pathlib import Path

from sigforge.core.observability.analysis_trace.context import (
    bind_recorder,
    get_recorder,
    reset_recorder,
)
from sigforge.core.observability.analysis_trace.models import SpanKind
from sigforge.core.observability.analysis_trace.recorder import NullRecorder, TraceRecorder
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def test_recorder_builds_span_tree(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("t1", symbol="BTC/USDT")
    rec = TraceRecorder(store, "t1")
    root = rec.start_span(SpanKind.LAYER, "l4")
    child = rec.start_span(SpanKind.PHASE, "debate", parent_span_id=root)
    rec.put_text_artifact(child, "hello debate", media_type="text/plain")
    rec.end_span(child)
    rec.end_span(root)
    rec.finalize(status="ok", decision_summary={"bias": "long"})
    spans = store.list_spans("t1")
    assert {s.name for s in spans} == {"l4", "debate"}
    assert store.get_trace("t1").decision_summary["bias"] == "long"


def test_null_recorder_is_default():
    assert isinstance(get_recorder(), NullRecorder)


def test_bind_exposes_recorder(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("t2", symbol="ETH/USDT")
    rec = TraceRecorder(store, "t2")
    token = bind_recorder(rec)
    try:
        assert get_recorder() is rec
    finally:
        reset_recorder(token)
