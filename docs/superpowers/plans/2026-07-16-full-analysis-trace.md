# Full Analysis Trace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a State-frozen Analysis Trace store (Span + Artifact) with CLI `list/show/export/replay/gc`, wired through L1–L4 and the LLM/Tool gateways, without changing EventStore lean replay semantics.

**Architecture:** Keep `EventBus`/`SQLiteEventStore` as thin layer milestones. Add `AnalysisTraceStore` (`data/analysis_traces.db` + `data/traces/<id>/`) as the authoritative frozen artifact store. `TraceContext` (contextvars) + `TraceRecorder` record spans; `ChatClient`/`ToolRegistry` are the only full-text LLM/Tool capture points. Hot→cold GC packs bundles after retention.

**Tech Stack:** Python 3.11+, Pydantic, SQLite, pathlib/zipfile, existing pytest + `AnalyzeService` harnesses.

**Spec:** [`docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md`](../specs/2026-07-16-full-analysis-trace-design.md)

## Global Constraints

- Replay is State-frozen only: zero LLM/exchange calls during `trace replay` / `export`.
- Never write LLM full text or full Tool I/O into EventStore payloads.
- Trace write failures must not fail `analyze` (`status=partial` + log).
- Index DB path is fixed: `data/analysis_traces.db`; artifacts under `data/traces/<trace_id>/`; cold at `data/traces/archive/<trace_id>.bundle`.
- MVP excludes UI, what-if re-run, OTel, neural internal steps, independent Planning subsystem.
- Existing `GET /trace/{id}/replay` remains EventStore lean timeline (do not break tests).

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/core/observability/analysis_trace/__init__.py` | Create — public exports |
| `src/sigforge/core/observability/analysis_trace/models.py` | Create — enums + Pydantic records |
| `src/sigforge/core/observability/analysis_trace/store.py` | Create — SQLite + filesystem |
| `src/sigforge/core/observability/analysis_trace/context.py` | Create — contextvars |
| `src/sigforge/core/observability/analysis_trace/recorder.py` | Create — TraceRecorder / NullRecorder |
| `src/sigforge/core/observability/analysis_trace/export.py` | Create — export package + hydrate |
| `src/sigforge/core/observability/analysis_trace/replay.py` | Create — state-frozen replay |
| `src/sigforge/core/observability/analysis_trace/gc.py` | Create — hot→cold |
| `src/sigforge/core/config/settings.py` | Modify — `AnalysisTraceSettings` on `SigForgeSettings` |
| `config/sigforge.yaml` | Modify — `observability.analysis_trace` defaults |
| `src/sigforge/application/factory.py` | Modify — bind/finalize recorder in `AnalyzeService.analyze` |
| `src/sigforge/intelligence/llm_client.py` | Modify — record `llm` spans |
| `src/sigforge/intelligence/tools/registry.py` | Modify — record `tool` spans |
| `src/sigforge/layer1_data/hub.py` | Modify — `layer`/`degrade` + snapshot artifact |
| `src/sigforge/layer2_forecast/engine.py` | Modify — `layer` + ensemble `calc` |
| `src/sigforge/layer4_decision/json_agents/rule_engine.py` | Modify — score path `calc` steps |
| `src/sigforge/layer4_decision/orchestrator.py` | Modify — `phase`/`agent` spans |
| `src/sigforge/cli/trace_cmd.py` | Create — CLI surface |
| `src/sigforge/cli/main.py` | Modify — register `trace` |
| `docs/cli-command-manual.md` | Modify — document `trace` commands |
| `docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md` | Modify — status → 计划已就绪 |
| `tests/test_analysis_trace_store.py` | Create |
| `tests/test_analysis_trace_recorder.py` | Create |
| `tests/test_analysis_trace_gateways.py` | Create |
| `tests/test_analysis_trace_export_replay_gc.py` | Create |
| `tests/test_analysis_trace_cli.py` | Create |
| `tests/test_analysis_trace_analyze_wire.py` | Create |

---

### Task 1: Models + Store (SQLite + filesystem)

**Files:**
- Create: `src/sigforge/core/observability/analysis_trace/models.py`
- Create: `src/sigforge/core/observability/analysis_trace/store.py`
- Create: `src/sigforge/core/observability/analysis_trace/__init__.py`
- Test: `tests/test_analysis_trace_store.py`

**Interfaces:**
- Produces:
  - `SpanKind` StrEnum: `layer|phase|agent|llm|tool|calc|degrade`
  - `TierPolicy` StrEnum: `hot_only|promote_to_cold|summarize_on_cold`
  - `AnalysisTraceRecord`, `SpanRecord`, `ArtifactRecord` (Pydantic)
  - `AnalysisTraceStore(root: Path)` with:
    - `start_trace(trace_id, *, symbol, profile="") -> None`
    - `upsert_span(span: SpanRecord) -> None`
    - `put_artifact(trace_id, *, media_type, data: bytes, tier_policy, span_id=None) -> ArtifactRecord`
    - `finalize_trace(trace_id, *, status, decision_summary: dict) -> None`
    - `get_trace(trace_id) -> AnalysisTraceRecord | None`
    - `list_traces(*, symbol=None, tier=None, limit=50) -> list[AnalysisTraceRecord]`
    - `list_spans(trace_id) -> list[SpanRecord]`
    - `read_artifact(artifact_id) -> bytes`
    - `attach_artifact_ref(span_id, artifact_id) -> None`
    - `set_tier(trace_id, tier, *, archive_path=None) -> None`
    - `delete_hot_files(trace_id, *, keep_artifact_ids: set[str] | None = None) -> None`

- [ ] **Step 1: Write failing store tests**

```python
# tests/test_analysis_trace_store.py
from pathlib import Path
from sigforge.core.observability.analysis_trace.models import (
    SpanKind, SpanRecord, TierPolicy,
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
```

- [ ] **Step 2: Run test — expect FAIL**

```powershell
cd D:\SigForge
.\.venv\Scripts\Activate.ps1
pytest tests/test_analysis_trace_store.py -v --tb=short
```

Expected: FAIL (module missing)

- [ ] **Step 3: Implement models + store**

`models.py` — Pydantic models with `span_id`/`artifact_id` defaulting to `uuid.uuid4().hex`; timestamps UTC ISO.

`store.py` schema:

```sql
CREATE TABLE IF NOT EXISTS analysis_traces (
  trace_id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL,
  profile TEXT NOT NULL DEFAULT '',
  started_at TEXT NOT NULL,
  ended_at TEXT,
  status TEXT NOT NULL DEFAULT 'running',
  config_fingerprint TEXT NOT NULL DEFAULT '',
  decision_summary TEXT NOT NULL DEFAULT '{}',
  storage_tier TEXT NOT NULL DEFAULT 'hot',
  archive_path TEXT
);
CREATE TABLE IF NOT EXISTS spans (
  span_id TEXT PRIMARY KEY,
  trace_id TEXT NOT NULL,
  parent_span_id TEXT,
  kind TEXT NOT NULL,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  attrs TEXT NOT NULL DEFAULT '{}',
  artifact_refs TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_spans_trace ON spans(trace_id);
CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY,
  trace_id TEXT NOT NULL,
  media_type TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size INTEGER NOT NULL,
  rel_path TEXT NOT NULL,
  tier_policy TEXT NOT NULL,
  truncated INTEGER NOT NULL DEFAULT 0
);
```

Root layout: `{root}/analysis_traces.db`, `{root}/traces/<trace_id>/<artifact_id>.bin` (or extension from media_type). Constructor: `AnalysisTraceStore(root: Path)` where tests pass `tmp_path` and production uses `Path("data")`.

Truncate in `put_artifact` if `max_bytes` kwarg exceeded (default 2_000_000): set `truncated=True`, store sliced bytes.

- [ ] **Step 4: Run tests — expect PASS**

```powershell
pytest tests/test_analysis_trace_store.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace tests/test_analysis_trace_store.py
git commit -m "feat(trace): add AnalysisTraceStore models and SQLite+fs store"
```

---

### Task 2: Context + Recorder + Settings

**Files:**
- Create: `src/sigforge/core/observability/analysis_trace/context.py`
- Create: `src/sigforge/core/observability/analysis_trace/recorder.py`
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `config/sigforge.yaml`
- Test: `tests/test_analysis_trace_recorder.py`

**Interfaces:**
- Produces:
  - `get_recorder() -> TraceRecorderProtocol`
  - `bind_recorder(recorder) -> token` / `reset_recorder(token)`
  - `TraceRecorder(store, trace_id, *, capture_llm=True, capture_tool=True, capture_calc=True, max_artifact_bytes=2_000_000, max_calc_steps=200)`
    - `start_span(kind, name, *, parent_span_id=None, attrs=None) -> str` (span_id)
    - `end_span(span_id, *, status="ok", attrs=None) -> None`
    - `put_json_artifact(span_id, obj, *, media_type="application/json", tier_policy=PROMOTE_TO_COLD) -> str`
    - `put_text_artifact(span_id, text, *, media_type="text/plain", tier_policy=PROMOTE_TO_COLD) -> str`
    - `record_calc_steps(span_id, steps: list[dict], *, tier_policy=HOT_ONLY) -> str | None`
    - `finalize(*, status="ok", decision_summary: dict) -> None`
  - `NullRecorder` — all methods no-op; `start_span` returns `""`
  - Settings:
```python
class AnalysisTraceCaptureSettings(BaseModel):
    llm_full_text: bool = True
    tool_io: bool = True
    calc_steps: bool = True

class AnalysisTraceLimitsSettings(BaseModel):
    max_artifact_bytes: int = Field(default=2_000_000, ge=1024)
    max_calc_steps_per_span: int = Field(default=200, ge=1)

class AnalysisTraceSettings(BaseModel):
    enabled: bool = True
    hot_retention_days: int = Field(default=14, ge=1)
    data_root: str = "data"
    capture: AnalysisTraceCaptureSettings = Field(default_factory=AnalysisTraceCaptureSettings)
    limits: AnalysisTraceLimitsSettings = Field(default_factory=AnalysisTraceLimitsSettings)

class ObservabilitySettings(BaseModel):
    analysis_trace: AnalysisTraceSettings = Field(default_factory=AnalysisTraceSettings)
```
  Add `observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)` on `SigForgeSettings`.

- [ ] **Step 1: Write failing recorder tests**

```python
# tests/test_analysis_trace_recorder.py
from pathlib import Path
from sigforge.core.observability.analysis_trace.context import bind_recorder, get_recorder, reset_recorder
from sigforge.core.observability.analysis_trace.recorder import TraceRecorder, NullRecorder
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore
from sigforge.core.observability.analysis_trace.models import SpanKind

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
```

- [ ] **Step 2: Run — expect FAIL**

```powershell
pytest tests/test_analysis_trace_recorder.py -v --tb=short
```

- [ ] **Step 3: Implement context + recorder + settings + yaml**

`context.py`:

```python
import contextvars
from sigforge.core.observability.analysis_trace.recorder import NullRecorder, TraceRecorderProtocol

_recorder: contextvars.ContextVar[TraceRecorderProtocol] = contextvars.ContextVar(
    "analysis_trace_recorder", default=NullRecorder()
)

def get_recorder() -> TraceRecorderProtocol: ...
def bind_recorder(recorder: TraceRecorderProtocol):
    return _recorder.set(recorder)
def reset_recorder(token) -> None:
    _recorder.reset(token)
```

`recorder.py`: wrap store calls in `try/except Exception`; on failure set internal `_partial=True`, log with `logging.getLogger(__name__).exception`, never raise to caller. `finalize` writes `status="partial"` if `_partial`.

`config/sigforge.yaml` append:

```yaml
observability:
  analysis_trace:
    enabled: true
    hot_retention_days: 14
    data_root: data
    capture:
      llm_full_text: true
      tool_io: true
      calc_steps: true
    limits:
      max_artifact_bytes: 2000000
      max_calc_steps_per_span: 200
```

- [ ] **Step 4: Run — expect PASS**

```powershell
pytest tests/test_analysis_trace_recorder.py tests/test_analysis_trace_store.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace src/sigforge/core/config/settings.py config/sigforge.yaml tests/test_analysis_trace_recorder.py
git commit -m "feat(trace): add TraceRecorder contextvars and observability settings"
```

---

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

    # Patch the provider branch used by chat — simplest: monkeypatch ChatClient.chat body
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

- [ ] **Step 2: Run — expect FAIL** (no recording)

- [ ] **Step 3: Implement gateway hooks**

In `ChatClient.chat`:
1. Split provider call into `_invoke_provider(...)`.
2. Before/after: `rec = get_recorder()`; if not null and capture: `span_id = rec.start_span(SpanKind.LLM, f"llm:{self.model}", attrs={...})`; on success `put_json_artifact` with `{"system","user","completion","provider","model"}`; `end_span`; on exception end_span status=error then re-raise.

In `ToolRegistry.call`:
1. After validation, start `tool` span with name=tool name.
2. On result: artifact `{"args","ok","data"|"error"}` (JSON-serialize with default=str); end span.
3. Wrap recording in try/except so tool handler errors still propagate cleanly after span end.

- [ ] **Step 4: Run — expect PASS**

```powershell
pytest tests/test_analysis_trace_gateways.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/intelligence/llm_client.py src/sigforge/intelligence/tools/registry.py tests/test_analysis_trace_gateways.py
git commit -m "feat(trace): record LLM and tool I/O via gateway hooks"
```

---

### Task 4: Wire AnalyzeService + L1 / L2 / L4 / rule calc

**Files:**
- Modify: `src/sigforge/application/factory.py` (`AnalyzeService.analyze`)
- Modify: `src/sigforge/layer1_data/hub.py`
- Modify: `src/sigforge/layer2_forecast/engine.py`
- Modify: `src/sigforge/layer4_decision/orchestrator.py`
- Modify: `src/sigforge/layer4_decision/json_agents/rule_engine.py`
- Test: `tests/test_analysis_trace_analyze_wire.py`

**Interfaces:**
- `AnalyzeService.analyze` creates store from `settings.observability.analysis_trace` when `enabled`; `start_trace`; `bind_recorder`; `try/finally: finalize + reset`.
- L1: around `get_snapshot`, start `layer:l1`; when source meta has `degraded`/`fallback_errors`, emit `degrade` child span; put snapshot JSON artifact (OHLCV truncated to last N bars, attrs `bars_kept`).
- L2: `layer:l2` around `predict`/`forecast`; after `_ensemble`, `calc` span with steps listing each model_id weight + merged return.
- L4: phase spans `analysts`, `debate`, `risk`, `pm`, `supervisor`; each debate round as `agent` span; agent report JSON artifact (summary fields only if huge).
- Rule engine: when scoring, if `capture_calc`, append steps like `{"op":"ma_signal","value":...}` via `get_recorder().record_calc_steps` on a short-lived `calc` span (or attach to current agent span). Cap at `max_calc_steps_per_span`.

- [ ] **Step 1: Write failing wire test**

Reuse patterns from `tests/test_analyze_service.py` (fake hub / paper mode). Assert after `analyze`:
- `store.get_trace(result.trace_id)` exists
- at least one span kind in `{layer, phase}`
- EventStore lean replay still works (`bus.replay` includes prior event types)

```python
@pytest.mark.asyncio
async def test_analyze_writes_analysis_trace(tmp_path, monkeypatch):
    # build SigForgeApp with data_root overridden to tmp_path via settings monkeypatch
    # result = await AnalyzeService(app).analyze("BTC/USDT")
    # store = AnalysisTraceStore(tmp_path)
    # assert store.get_trace(result.trace_id) is not None
    # assert store.list_spans(result.trace_id)
```

Read `tests/test_analyze_service.py` and mirror its fixture style; force `observability.analysis_trace.data_root` to `str(tmp_path)`.

- [ ] **Step 2: Run — expect FAIL** (no trace row)

- [ ] **Step 3: Implement wiring**

`AnalyzeService.analyze` skeleton addition after `trace = ...`:

```python
from sigforge.core.observability.analysis_trace.context import bind_recorder, reset_recorder
from sigforge.core.observability.analysis_trace.recorder import TraceRecorder, NullRecorder
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore

cfg = getattr(self._app.settings, "observability", None)
at = cfg.analysis_trace if cfg else None
token = None
rec: TraceRecorder | NullRecorder = NullRecorder()
if at and at.enabled:
    store = AnalysisTraceStore(Path(at.data_root))
    store.start_trace(trace, symbol=symbol, profile=profile or "")
    rec = TraceRecorder(
        store, trace,
        capture_llm=at.capture.llm_full_text,
        capture_tool=at.capture.tool_io,
        capture_calc=at.capture.calc_steps,
        max_artifact_bytes=at.limits.max_artifact_bytes,
        max_calc_steps=at.limits.max_calc_steps_per_span,
    )
    token = bind_recorder(rec)
try:
    # existing analyze body ...
    decision_summary = {
        "action": getattr(intent, "action", None) if intent else None,
        "regime": getattr(state, "get", lambda *_: None)("regime") if state else None,
    }
    # build a plain dict from decision/intent safely
finally:
    try:
        rec.finalize(status="ok", decision_summary=decision_summary if "decision_summary" in dir() else {})
    except Exception:
        pass
    if token is not None:
        reset_recorder(token)
```

Use real fields available on `AnalyzeResult` / `DecisionState` (read schemas); keep summary small.

L1/L2/L4: use `get_recorder()`; if `start_span` returns `""` (null), skip further work.

- [ ] **Step 4: Run wire + prior gateway/store tests**

```powershell
pytest tests/test_analysis_trace_analyze_wire.py tests/test_analyze_service.py -v --tb=short
```

Expected: PASS; existing analyze tests still green.

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/application/factory.py src/sigforge/layer1_data/hub.py src/sigforge/layer2_forecast/engine.py src/sigforge/layer4_decision/orchestrator.py src/sigforge/layer4_decision/json_agents/rule_engine.py tests/test_analysis_trace_analyze_wire.py
git commit -m "feat(trace): wire AnalyzeService and L1-L4 span capture"
```

---

### Task 5: Export + Replay + GC

**Files:**
- Create: `src/sigforge/core/observability/analysis_trace/export.py`
- Create: `src/sigforge/core/observability/analysis_trace/replay.py`
- Create: `src/sigforge/core/observability/analysis_trace/gc.py`
- Test: `tests/test_analysis_trace_export_replay_gc.py`

**Interfaces:**
- `export_trace(store, trace_id, dest: Path) -> Path`  
  Writes `dest/manifest.json`, `spans.jsonl`, `artifacts/<id>`; if tier=cold, call `hydrate_bundle` first.
- `replay_trace(store, trace_id) -> list[dict]`  
  Ordered by `(started_at, span_id)`; each item `{span, artifacts?: [...], artifact_missing?: bool}`; **no network**.
- `gc_hot_traces(store, *, retention_days, dry_run=False) -> list[str]`  
  For traces with `ended_at` older than retention and tier=hot: zip bundle of spans + `promote_to_cold` artifacts to `traces/archive/<id>.bundle`; update `storage_tier=cold`, `archive_path`; delete hot artifact files with `hot_only` policy; keep DB row + decision_summary.

Bundle format: zip containing `manifest.json`, `spans.jsonl`, `artifacts/*`.

- [ ] **Step 1: Write failing tests**

```python
def test_export_replay_roundtrip(tmp_path: Path):
    # start_trace, spans+artifacts, finalize
    # out = export_trace(store, "t1", tmp_path / "out")
    # assert (out / "manifest.json").exists()
    # events = replay_trace(store, "t1")
    # assert events[0]["span"]["name"] ...

def test_gc_moves_to_cold_and_replay_hydrates(tmp_path: Path, monkeypatch):
    # create old ended_at via direct SQL or store helper
    # gc_hot_traces(store, retention_days=0)
    # assert get_trace.storage_tier == "cold"
    # assert archive exists
    # events = replay_trace(store, "t1")  # must hydrate
    # assert events
```

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: Implement export/replay/gc**

`hydrate_bundle(store, trace_id)`: if hot files missing and `archive_path` set, extract artifacts needed for replay into a temp or restore under `traces/<id>/` for read; prefer read-from-zip without permanently restoring when possible (`ZipFile.open`).

For missing `hot_only` artifacts after GC: replay item includes `"artifact_missing": True`.

- [ ] **Step 4: Run — expect PASS**

```powershell
pytest tests/test_analysis_trace_export_replay_gc.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace/export.py src/sigforge/core/observability/analysis_trace/replay.py src/sigforge/core/observability/analysis_trace/gc.py tests/test_analysis_trace_export_replay_gc.py
git commit -m "feat(trace): add export, state-frozen replay, and hot/cold GC"
```

---

### Task 6: CLI + docs + regression

**Files:**
- Create: `src/sigforge/cli/trace_cmd.py`
- Modify: `src/sigforge/cli/main.py`
- Modify: `docs/cli-command-manual.md`
- Modify: `docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md` (status: 计划已就绪 / 实现中)
- Test: `tests/test_analysis_trace_cli.py`

**Interfaces:**
- Commands under `sig-forge trace`:
  - `list [--symbol S] [--tier hot|cold] [--json]`
  - `show <trace_id> [--full] [--layer NAME] [--json]`
  - `export <trace_id> [-o PATH]`
  - `replay <trace_id> [--format json|md]`
  - `gc [--dry-run]`
- Resolve store via `load_sigforge_settings().observability.analysis_trace.data_root`.

- [ ] **Step 1: Write CLI tests** using `main(["trace", "list", "--json"])` pattern from other CLI tests (search `tests/test_cli` or `tools` tests). Seed a store under tmp_path and monkeypatch settings `data_root`.

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: Implement `trace_cmd.py` and register in `main.py`**

Mirror `cli/tools.py` structure (`register_parsers` / `dispatch`).

`show` default: print indented span tree (kind/name/status/duration); `--full` prints artifact previews (truncate to 500 chars).

`replay --format md`: human timeline; `json`: list from `replay_trace`.

Document in `docs/cli-command-manual.md` a short section clarifying:
- `trace replay` = Analysis Trace state-frozen
- `GET /trace/{id}/replay` / event store = lean milestones
- `replay-backtest` = historical OHLCV recompute

- [ ] **Step 4: Full regression slice**

```powershell
pytest tests/test_analysis_trace_*.py tests/test_analyze_service.py tests/test_foundation_integration.py tests/test_report_tool_trace.py -v --tb=short
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/cli/trace_cmd.py src/sigforge/cli/main.py docs/cli-command-manual.md docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md tests/test_analysis_trace_cli.py
git commit -m "feat(trace): add CLI list/show/export/replay/gc and docs"
```

---

## Spec coverage checklist

| Spec requirement | Task |
|------------------|------|
| Dual-store boundary; no fat EventStore payloads | 1, 3, 4 (Global Constraints) |
| Models Span/Artifact/Trace + hot paths | 1 |
| TraceContext + Recorder + NullRecorder | 2 |
| Settings + yaml | 2 |
| ChatClient / ToolRegistry capture | 3 |
| L1 degrade + snapshot; L2/L4 phases; calc | 4 |
| AnalyzeService bind/finalize; analyze not fail on trace errors | 2, 4 |
| export / replay state-frozen | 5 |
| hot/cold GC | 5 |
| CLI first entry | 6 |
| EventStore `/trace/{id}/replay` unchanged | 4, 6 regression |
| UI / what-if / OTel / Planning / neural internals | Explicitly out of scope |

## Placeholder / consistency self-review

- No TBD steps; store path fixed to `{data_root}/analysis_traces.db` with `data_root` default `data`.
- Method names aligned across tasks: `start_span` / `end_span` / `put_json_artifact` / `finalize` / `export_trace` / `replay_trace` / `gc_hot_traces`.
- `SpanKind` values match the spec table.

---
