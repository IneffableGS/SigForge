# Task 3 Report: LLM + Tool gateway capture

**Status:** DONE  
**Commit:** `cb8ae50` — feat(trace): record LLM and tool I/O via gateway hooks  
**Branch:** `feature/full-analysis-trace`

## Summary

Wired `ChatClient.chat` and `ToolRegistry.call` to record `llm` / `tool` spans via `get_recorder()` when the bound recorder is not `NullRecorder` and the corresponding `capture_llm` / `capture_tool` flag is true. Recording failures are isolated and never alter chat/tool return values; provider exceptions are re-raised after ending the LLM span with `status=error`.

Also fixed a latent Task 2 bug: `TraceRecorder.end_span` was overwriting DB `artifact_refs` from stale in-memory spans after `put_*_artifact`. In-memory refs are now synced on put so put-then-end preserves attachments.

## Deliverables

| File | Action |
|------|--------|
| `tests/test_analysis_trace_gateways.py` | Created — brief gateway tests |
| `src/sigforge/intelligence/llm_client.py` | Modified — `_invoke_provider` + LLM span/artifact hooks |
| `src/sigforge/intelligence/tools/registry.py` | Modified — TOOL span/artifact hooks after validation |
| `src/sigforge/core/observability/analysis_trace/recorder.py` | Modified — sync in-memory `artifact_refs` on put |

## TDD Flow

1. Wrote failing tests per brief → chat failed (`AttributeError: no _invoke_provider`); tool failed (`0 == 1` LLM/TOOL spans).
2. Implemented gateway hooks; chat still failed (`artifact_refs` empty) due to recorder wipe-on-`end_span`.
3. Fixed `TraceRecorder` to `_remember_artifact_ref` after successful put.
4. Re-ran → **2 gateway + 3 recorder tests passed**.

## Interface Compliance

### `ChatClient`
- Provider call extracted to `_invoke_provider(system, user, max_tokens, temperature)`.
- `chat` binds via `get_recorder()`; skips when `NullRecorder` or `_capture_llm` is false.
- Starts `SpanKind.LLM` named `llm:{model}` with `provider`/`model` attrs.
- On success: JSON artifact `{"system","user","completion","provider","model"}` then `end_span(ok)`.
- On provider failure: `end_span(error)` then re-raise.
- Recording wrapped in try/except; return value unchanged.

### `ToolRegistry.call`
- After auth/validation success: start `SpanKind.TOOL` with tool name.
- Handler exceptions still become `ToolResult(ok=False, error=...)` (existing behavior).
- Artifact `{"args","ok","data"|"error"}`; span status `ok`/`error` from result.
- Recording failures logged; result always returned as before.
- Skips when `NullRecorder` or `_capture_tool` is false.

### Capture flags
- Not public properties; checked via `getattr(rec, "_capture_llm"|"_capture_tool", True)` plus `isinstance(..., NullRecorder)`.

### EventStore
- No EventStore writes; only Analysis Trace via recorder/store.

## Self-Review

| Check | Result |
|-------|--------|
| Brief tests pass | ✓ |
| NullRecorder / capture flags skip | ✓ (code path) |
| Recording errors non-fatal | ✓ |
| Provider exceptions re-raised | ✓ |
| Tool handler errors still return ToolResult | ✓ |
| No EventStore coupling | ✓ |
| Task 2 recorder tests still pass | ✓ |
| Artifact refs survive put-then-end | ✓ (recorder fix) |

### Minor notes (non-blocking)

- Capture flags remain private (`_capture_*`); could expose read-only properties later.
- No dedicated test yet for `capture_llm=False` / recording-error isolation / provider exception path.
- Early validation failures in `ToolRegistry.call` (unknown tool, auth, schema) intentionally do not open a tool span.

## Test Summary

```
tests/test_analysis_trace_gateways.py::test_chat_records_llm_artifact PASSED
tests/test_analysis_trace_gateways.py::test_tool_records_io PASSED
tests/test_analysis_trace_recorder.py — 3 passed
5 passed in 0.95s
```

## Next Steps (Task 4+)

- Bind recorder in analyze pipeline from `observability.analysis_trace` settings.
- Optionally add gateway tests for capture-flag off and provider error span status.
