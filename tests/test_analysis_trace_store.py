from pathlib import Path

from sigforge.core.observability.analysis_trace.models import (
    SpanKind,
    SpanRecord,
    TierPolicy,
)
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def test_start_put_artifact_list_spans(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("t1", symbol="BTC/USDT", profile="sigforge")
    art = store.put_artifact(
        "t1",
        media_type="application/json",
        data=b'{"ok":true}',
        tier_policy=TierPolicy.PROMOTE_TO_COLD,
    )
    span = SpanRecord(
        span_id="s1",
        trace_id="t1",
        parent_span_id=None,
        kind=SpanKind.LAYER,
        name="l1",
        status="ok",
        attrs={"bars_kept": 10},
        artifact_refs=[art.artifact_id],
    )
    store.upsert_span(span)
    store.finalize_trace("t1", status="ok", decision_summary={"action": "hold"})
    tr = store.get_trace("t1")
    assert tr is not None
    assert tr.symbol == "BTC/USDT"
    assert tr.storage_tier == "hot"
    assert tr.decision_summary["action"] == "hold"
    spans = store.list_spans("t1")
    assert len(spans) == 1
    assert store.read_artifact(art.artifact_id) == b'{"ok":true}'
    assert (tmp_path / "traces" / "t1").is_dir()
    assert (tmp_path / "analysis_traces.db").is_file()
