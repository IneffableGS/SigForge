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
  - `NullRecorder` 鈥?all methods no-op; `start_span` returns `""`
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

- [ ] **Step 2: Run 鈥?expect FAIL**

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

- [ ] **Step 4: Run 鈥?expect PASS**

```powershell
pytest tests/test_analysis_trace_recorder.py tests/test_analysis_trace_store.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace src/sigforge/core/config/settings.py config/sigforge.yaml tests/test_analysis_trace_recorder.py
git commit -m "feat(trace): add TraceRecorder contextvars and observability settings"
```

---
