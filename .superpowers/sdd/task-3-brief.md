### Task 3: LLM + Tool gateway capture

**Files:**
- Modify: `src/sigforge/intelligence/llm_client.py`
- Modify: `src/sigforge/intelligence/tools/registry.py`
- Test: `tests/test_analysis_trace_gateways.py`

**Interfaces:**
- Consumes: `get_recorder()`, `SpanKind.LLM` / `SpanKind.TOOL`
- Behavior: If recorder is `NullRecorder` or capture flags false, skip recording. Recording errors never change chat/tool return values.

- [ ] **Step 1: Write failing gateway tests**

```python
# tests/test_analysis_trace_gateways.py
import pytest
from pathlib import Path
from sigforge.core.observability.analysis_trace.context import bind_recorder, reset_recorder
from sigforge.core.observability.analysis_trace.recorder import TraceRecorder
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore
from sigforge.core.observability.analysis_trace.models import SpanKind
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

    # Patch the provider branch used by chat 鈥?simplest: monkeypatch ChatClient.chat body
    # by replacing _client path: instead wrap via monkeypatch.setattr on a helper if added,
    # OR monkeypatch the whole chat after injecting a stub that still calls record hooks.
    # Preferred implementation: extract _invoke_provider; test calls real chat with mocked invoke.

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

    reg.register(ToolDef(
        name="ping",
        description="ping",
        auth_level=AuthLevel.NONE,
        input_schema={"type": "object", "properties": {}, "additionalProperties": True},
        handler=handler,
    ))
    try:
        result = await reg.call("ping", {"x": 1}, ToolContext())
        assert result.ok
    finally:
        reset_recorder(token)
        rec.finalize(status="ok", decision_summary={})
    spans = [s for s in store.list_spans("t1") if s.kind == SpanKind.TOOL]
    assert len(spans) == 1
    assert spans[0].name == "ping"
```

Adapt `ToolDef`/`ToolContext` fields to match `src/sigforge/intelligence/tools/types.py` exactly (read file first).

- [ ] **Step 2: Run 鈥?expect FAIL** (no recording)

- [ ] **Step 3: Implement gateway hooks**

In `ChatClient.chat`:
1. Split provider call into `_invoke_provider(...)`.
2. Before/after: `rec = get_recorder()`; if not null and capture: `span_id = rec.start_span(SpanKind.LLM, f"llm:{self.model}", attrs={...})`; on success `put_json_artifact` with `{"system","user","completion","provider","model"}`; `end_span`; on exception end_span status=error then re-raise.

In `ToolRegistry.call`:
1. After validation, start `tool` span with name=tool name.
2. On result: artifact `{"args","ok","data"|"error"}` (JSON-serialize with default=str); end span.
3. Wrap recording in try/except so tool handler errors still propagate cleanly after span end.

- [ ] **Step 4: Run 鈥?expect PASS**

```powershell
pytest tests/test_analysis_trace_gateways.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/intelligence/llm_client.py src/sigforge/intelligence/tools/registry.py tests/test_analysis_trace_gateways.py
git commit -m "feat(trace): record LLM and tool I/O via gateway hooks"
```

---
