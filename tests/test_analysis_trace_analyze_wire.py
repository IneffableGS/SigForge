import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.analysis_trace.models import SpanKind
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


@pytest.mark.asyncio
async def test_analyze_writes_analysis_trace(tmp_path, monkeypatch):
    app = build_paper_app(
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    assert app.settings is not None
    at = app.settings.observability.analysis_trace.model_copy(
        update={"enabled": True, "data_root": str(tmp_path)},
    )
    observability = app.settings.observability.model_copy(update={"analysis_trace": at})
    monkeypatch.setattr(
        app,
        "settings",
        app.settings.model_copy(update={"observability": observability}),
    )

    result = await AnalyzeService(app).analyze("BTC/USDT")

    store = AnalysisTraceStore(tmp_path)
    assert store.get_trace(result.trace_id) is not None
    spans = store.list_spans(result.trace_id)
    assert spans
    kinds = {s.kind for s in spans}
    assert kinds & {SpanKind.LAYER, SpanKind.PHASE}

    replayed = await app.bus.replay(result.trace_id)
    types = {e.event_type for e in replayed}
    assert EventType.MARKET_DATA in types
    assert EventType.FORECAST in types
    assert EventType.RESEARCH in types
