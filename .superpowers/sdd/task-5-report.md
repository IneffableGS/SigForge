# Task 5 Report: Export + Replay + GC

**Status:** DONE  
**Commit:** `de49b36` — feat(trace): add export, state-frozen replay, and hot/cold GC  
**Branch:** `feature/full-analysis-trace`

## Summary

Implemented Analysis Trace export packages, state-frozen replay (zero network), and hot→cold GC with zip bundles. Cold traces hydrate via `ZipFile.open` (no permanent hot restore). After GC, missing `hot_only` artifacts mark `artifact_missing` without failing the whole replay.

## Deliverables

| File | Action |
|------|--------|
| `src/sigforge/core/observability/analysis_trace/export.py` | Created — `export_trace`, `hydrate_bundle`, `read_artifact_bytes`, `write_bundle` |
| `src/sigforge/core/observability/analysis_trace/replay.py` | Created — `replay_trace` |
| `src/sigforge/core/observability/analysis_trace/gc.py` | Created — `gc_hot_traces` |
| `tests/test_analysis_trace_export_replay_gc.py` | Created — roundtrip + GC hydrate |

## TDD Flow

1. Wrote failing tests (`ModuleNotFoundError` for missing modules).
2. Implemented export / replay / gc.
3. Verified green: **2 passed** in `test_analysis_trace_export_replay_gc.py`; store + recorder regression **4 passed**.

## Interface Compliance

### `export_trace(store, trace_id, dest) -> Path`
- Writes `dest/manifest.json`, `spans.jsonl`, `artifacts/<artifact_id>`.
- If `storage_tier=cold`, calls `hydrate_bundle` first; reads promote artifacts from zip when hot files are gone.
- Skips missing `hot_only` artifacts in export (does not fail).

### `replay_trace(store, trace_id) -> list[dict]`
- Ordered by store `list_spans` (`started_at, span_id`).
- Each item: `{span, artifacts?: [...], artifact_missing?: bool}`.
- Artifact entries include `artifact_id`, `data` (bytes), plus metadata when available.
- **No network / LLM / exchange calls** — filesystem + zip only.

### `hydrate_bundle(store, trace_id)`
- Validates cold `archive_path` exists; returns archive `Path`.
- Prefer read-from-zip via `read_artifact_bytes` / `ZipFile.open` (no permanent restore under `traces/<id>/`).

### `gc_hot_traces(store, *, retention_days, dry_run=False) -> list[str]`
- Selects hot traces with `ended_at` older than retention cutoff.
- `dry_run=True`: returns candidate ids without mutation.
- Else: writes `traces/archive/<id>.bundle` (manifest + spans + `promote_to_cold` / `summarize_on_cold` artifacts), `set_tier(cold, archive_path=...)`, `delete_hot_files` (drops `hot_only` and packed promote files).
- Keeps DB row + `decision_summary`.

### Bundle format
Zip containing `manifest.json`, `spans.jsonl`, `artifacts/<id>`.

## Global Constraints

| Constraint | Result |
|------------|--------|
| Replay state-frozen (zero LLM/exchange) | ✓ |
| No LLM/tool payloads in EventStore | ✓ (unchanged; artifacts stay in AnalysisTraceStore) |
| Hot: `analysis_traces.db` + `traces/<id>/`; cold: `traces/archive/<id>.bundle` | ✓ |
| `hot_only` missing after GC → `artifact_missing`, no full-replay fail | ✓ |

## Self-Review

| Check | Result |
|-------|--------|
| Export package layout matches brief | ✓ |
| GC → cold + hydrate replay works | ✓ |
| `hot_only` omitted from bundle; replay marks missing | ✓ |
| Dry-run does not mutate tier | ✓ |
| Prior store/recorder tests still green | ✓ |
| Commit message matches brief | ✓ `de49b36` |

### Minor notes (non-blocking)

- Replay/export use `store._connect` / `store._root` for artifact listing (no public `list_artifacts` yet; CLI task may want a store helper).
- `summarize_on_cold` is packed like `promote_to_cold` (no separate summary transform in MVP).
- Empty `traces/<id>/` directories may remain after GC file deletion.

## Test Summary

```
tests/test_analysis_trace_export_replay_gc.py::test_export_replay_roundtrip PASSED
tests/test_analysis_trace_export_replay_gc.py::test_gc_moves_to_cold_and_replay_hydrates PASSED
tests/test_analysis_trace_store.py + recorder — 4 passed
6 passed in ~0.7s
```

## Next Steps (Task 6+)

- CLI: `sig-forge trace list/show/export/replay/gc`
- Optional: public `AnalysisTraceStore.list_artifacts` for cleaner module boundaries
