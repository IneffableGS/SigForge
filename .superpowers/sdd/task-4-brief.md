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

- [ ] **Step 2: Run 鈥?expect FAIL** (no trace row)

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
