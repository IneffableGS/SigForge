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

- [ ] **Step 2: Run 鈥?expect FAIL**

- [ ] **Step 3: Implement export/replay/gc**

`hydrate_bundle(store, trace_id)`: if hot files missing and `archive_path` set, extract artifacts needed for replay into a temp or restore under `traces/<id>/` for read; prefer read-from-zip without permanently restoring when possible (`ZipFile.open`).

For missing `hot_only` artifacts after GC: replay item includes `"artifact_missing": True`.

- [ ] **Step 4: Run 鈥?expect PASS**

```powershell
pytest tests/test_analysis_trace_export_replay_gc.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace/export.py src/sigforge/core/observability/analysis_trace/replay.py src/sigforge/core/observability/analysis_trace/gc.py tests/test_analysis_trace_export_replay_gc.py
git commit -m "feat(trace): add export, state-frozen replay, and hot/cold GC"
```

---
