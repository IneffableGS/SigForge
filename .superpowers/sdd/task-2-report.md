# Task 2 Report: Context + Recorder + Settings

**Status:** DONE  
**Commit:** `011e149` — feat(trace): add TraceRecorder contextvars and observability settings  
**Branch:** `feature/full-analysis-trace`

## Summary

Implemented `TraceContext` (contextvars), `TraceRecorder`/`NullRecorder`, and `AnalysisTraceSettings` wired into `SigForgeSettings` + `config/sigforge.yaml` defaults per task brief.

## Deliverables

| File | Action |
|------|--------|
| `src/sigforge/core/observability/analysis_trace/context.py` | Created — `get_recorder`, `bind_recorder`, `reset_recorder` |
| `src/sigforge/core/observability/analysis_trace/recorder.py` | Created — `TraceRecorderProtocol`, `TraceRecorder`, `NullRecorder` |
| `src/sigforge/core/config/settings.py` | Modified — `AnalysisTrace*Settings`, `ObservabilitySettings`, field on `SigForgeSettings` |
| `config/sigforge.yaml` | Modified — `observability.analysis_trace.*` block |
| `tests/test_analysis_trace_recorder.py` | Created — 3 tests from brief |

## TDD Flow

1. Wrote failing tests → `ModuleNotFoundError` for `context` (expected).
2. Implemented context + recorder + settings + yaml.
3. Ran `pytest tests/test_analysis_trace_recorder.py tests/test_analysis_trace_store.py -v` → **4 passed**.

## Interface Compliance

- **Context:** `ContextVar[TraceRecorderProtocol]` defaulting to `NullRecorder()`; bind/reset token API matches brief.
- **TraceRecorder:** All methods delegate to `AnalysisTraceStore`; spans tracked in-memory for `end_span` attr merge; artifacts attached via `put_artifact(span_id=...)`.
- **NullRecorder:** All methods no-op; `start_span` returns `""`.
- **Error policy:** Store failures wrapped in `try/except`; `_partial=True` + `logger.exception`; never raises to caller; `finalize` writes `status="partial"` when partial.
- **Capture flags:** `capture_calc` gates `record_calc_steps`; `capture_llm`/`capture_tool` stored for downstream Task wiring.
- **Limits:** `max_artifact_bytes` passed to store; `max_calc_steps` caps step list before artifact write.
- **Settings:** Pydantic models with Field constraints; yaml path `observability.analysis_trace.*`; loads via `load_sigforge_settings('config')`.

## Self-Review

| Check | Result |
|-------|--------|
| Brief interfaces match | ✓ |
| Store API reused (no reinvention) | ✓ |
| Trace failures non-fatal | ✓ (code path; no dedicated error-injection test yet) |
| Task 1 store tests still pass | ✓ |
| Settings yaml round-trip | ✓ (manual verify with PYTHONPATH=worktree/src) |
| Linter clean on new files | ✓ |

### Minor Notes (non-blocking)

- `capture_llm` / `capture_tool` are constructor params but not yet enforced in `put_*` methods — intentional deferral to analyze-path integration (Task 3+).
- `__init__.py` not updated to re-export recorder/context symbols; brief did not require it.

## Test Summary

```
tests/test_analysis_trace_recorder.py::test_recorder_builds_span_tree PASSED
tests/test_analysis_trace_recorder.py::test_null_recorder_is_default PASSED
tests/test_analysis_trace_recorder.py::test_bind_exposes_recorder PASSED
tests/test_analysis_trace_store.py::test_start_put_artifact_list_spans PASSED
4 passed in 0.47s
```

## Next Steps (Task 3+)

- Wire `bind_recorder` into analyze pipeline using `observability.analysis_trace` settings.
- Enforce `capture_llm` / `capture_tool` on span kinds `LLM` / `TOOL`.
- Add error-injection test for partial finalize status.
