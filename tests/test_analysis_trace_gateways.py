import pytest
from pathlib import Path

from sigforge.core.observability.analysis_trace.context import bind_recorder, reset_recorder
from sigforge.core.observability.analysis_trace.models import SpanKind
from sigforge.core.observability.analysis_trace.recorder import TraceRecorder
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore
from sigforge.intelligence.llm_client import ChatClient
from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult


@pytest.mark.asyncio
async def test_chat_records_llm_artifact(tmp_path: Path, monkeypatch):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("t1", symbol="BTC/USDT")
    rec = TraceRecorder(store, "t1", capture_llm=True)
    token = bind_recorder(rec)
    client = ChatClient(provider="openai", model="fake", _client=object())

    async def fake_chat(**kwargs):
        return "MODEL SAYS LONG"

    monkeypatch.setattr(client, "_invoke_provider", fake_chat)
    try:
        out = await client.chat(system="sys", user="usr")
        assert out == "MODEL SAYS LONG"
    finally:
        reset_recorder(token)
        rec.finalize(status="ok", decision_summary={})
    spans = [s for s in store.list_spans("t1") if s.kind == SpanKind.LLM]
    assert len(spans) == 1
    art_id = spans[0].artifact_refs[0]
    body = store.read_artifact(art_id).decode("utf-8")
    assert "sys" in body and "MODEL SAYS LONG" in body


@pytest.mark.asyncio
async def test_tool_records_io(tmp_path: Path):
    store = AnalysisTraceStore(tmp_path)
    store.start_trace("t1", symbol="BTC/USDT")
    rec = TraceRecorder(store, "t1", capture_tool=True)
    token = bind_recorder(rec)
    reg = ToolRegistry()

    async def handler(args, ctx):
        return ToolResult(ok=True, data={"n": 1})

    reg.register(
        ToolDef(
            name="ping",
            description="ping",
            auth_level=AuthLevel.NONE,
            input_schema={"type": "object", "properties": {}, "additionalProperties": True},
            handler=handler,
        )
    )
    try:
        result = await reg.call("ping", {"x": 1}, ToolContext())
        assert result.ok
    finally:
        reset_recorder(token)
        rec.finalize(status="ok", decision_summary={})
    spans = [s for s in store.list_spans("t1") if s.kind == SpanKind.TOOL]
    assert len(spans) == 1
    assert spans[0].name == "ping"
