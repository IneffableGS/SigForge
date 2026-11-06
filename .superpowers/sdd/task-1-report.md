# Task 1 Report: Models + Store (SQLite + filesystem)

**Status:** DONE  
**Branch:** `feature/full-analysis-trace`  
**Commit:** `4c49569` — feat(trace): add AnalysisTraceStore models and SQLite+fs store

---

## Summary

Implemented the durable Analysis Trace store layer: Pydantic models (`SpanKind`, `TierPolicy`, `AnalysisTraceRecord`, `SpanRecord`, `ArtifactRecord`) and `AnalysisTraceStore` with SQLite index at `{root}/analysis_traces.db` and artifact files under `{root}/traces/<trace_id>/`.

Followed TDD per brief: failing import test → implement → single test passes → commit.

---

## Files Created

| File | Purpose |
|------|---------|
| `src/sigforge/core/observability/analysis_trace/models.py` | StrEnums + Pydantic records |
| `src/sigforge/core/observability/analysis_trace/store.py` | `AnalysisTraceStore` (SQLite + fs) |
| `src/sigforge/core/observability/analysis_trace/__init__.py` | Public re-exports |
| `tests/test_analysis_trace_store.py` | Brief-specified integration test |

---

## Interfaces Delivered

### Enums
- `SpanKind`: `layer | phase | agent | llm | tool | calc | degrade`
- `TierPolicy`: `hot_only | promote_to_cold | summarize_on_cold`

### Models
- IDs default via `uuid.uuid4().hex`; timestamps via UTC ISO (`datetime.now(timezone.utc).isoformat()`).
- `AnalysisTraceRecord`, `SpanRecord`, `ArtifactRecord` match design §4.1 fields.

### `AnalysisTraceStore(root: Path)`
| Method | Behavior |
|--------|----------|
| `start_trace(trace_id, *, symbol, profile="")` | Inserts trace row (`status=running`, `storage_tier=hot`); creates `traces/<trace_id>/` |
| `upsert_span(span)` | `INSERT OR REPLACE` into `spans` |
| `put_artifact(...)` | Writes `{artifact_id}{ext}` under trace dir; SHA256 + DB row; truncates at `max_bytes` (default 2_000_000); optional `span_id` auto-attaches ref |
| `finalize_trace(...)` | Sets `ended_at`, `status`, `decision_summary` JSON |
| `get_trace(trace_id)` | Returns `AnalysisTraceRecord` or `None` |
| `list_traces(*, symbol, tier, limit=50)` | Filtered list, newest first |
| `list_spans(trace_id)` | Ordered by `started_at, span_id` |
| `read_artifact(artifact_id)` | Reads bytes from `rel_path`; raises `FileNotFoundError` if missing |
| `attach_artifact_ref(span_id, artifact_id)` | Appends to span's `artifact_refs` JSON array |
| `set_tier(trace_id, tier, *, archive_path=None)` | Updates `storage_tier` + optional `archive_path` |
| `delete_hot_files(trace_id, *, keep_artifact_ids=None)` | Deletes artifact files not in keep set (GC helper) |

### Schema
SQLite DDL matches brief verbatim (three tables + `idx_spans_trace` index).

### Layout
- Index: `{root}/analysis_traces.db`
- Artifacts: `{root}/traces/<trace_id>/<artifact_id>.json|.txt|.bin` (extension from `media_type`)

---

## Test Results

```
pytest tests/test_analysis_trace_store.py -v --tb=short
1 passed in ~1.5s
```

Test `test_start_put_artifact_list_spans` verifies: trace start, artifact put + read, span upsert, finalize, get_trace fields, list_spans, filesystem layout, DB file presence.

---

## Self-Review

### Strengths
- Matches brief interfaces and SQL schema exactly.
- Follows existing `SQLiteEventStore` patterns (`executescript`, `row_factory`, JSON columns).
- Artifact truncation implemented per design §7 (`truncated` flag + sliced bytes).
- `put_artifact(span_id=...)` wires optional auto-attach for later Recorder convenience.

### Concerns / Deferred
1. **Single test coverage** — Brief only specifies one test; `attach_artifact_ref`, `set_tier`, `delete_hot_files`, truncation, and `list_traces` filters are untested. Acceptable for Task 1 scope; later tasks or Task 1.5 should add unit tests.
2. **No duplicate trace guard** — `start_trace` on existing `trace_id` raises SQLite integrity error rather than idempotent upsert. Recorder will call once per analyze; acceptable for now.
3. **Private helper imports** — `store.py` imports `_new_id` / `_utc_now_iso` from `models.py`. Works but couples modules; could extract to `_util.py` if reused widely.
4. **Span kind coercion** — `list_spans` passes DB string to Pydantic; Pydantic v2 coerces to `SpanKind` correctly (verified implicitly via round-trip in test).

### Out of Scope (correctly not implemented)
- TraceRecorder, CLI, export, GC bundle, ChatClient/ToolRegistry gateways.

---

## Verification Commands

```powershell
cd D:\SigForge\.worktrees\full-analysis-trace
$env:PYTHONPATH="src"
D:\SigForge\.venv\Scripts\pytest.exe tests/test_analysis_trace_store.py -v --tb=short
```

---

## Ready for Task 2

Store API is stable for `TraceRecorder` to depend on: `start_trace`, span CRUD, artifact put/read, finalize, tier/GC helpers.
