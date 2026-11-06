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

- [ ] **Step 2: Run test 鈥?expect FAIL**

```powershell
cd D:\SigForge
.\.venv\Scripts\Activate.ps1
pytest tests/test_analysis_trace_store.py -v --tb=short
```

Expected: FAIL (module missing)

- [ ] **Step 3: Implement models + store**

`models.py` 鈥?Pydantic models with `span_id`/`artifact_id` defaulting to `uuid.uuid4().hex`; timestamps UTC ISO.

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

- [ ] **Step 4: Run tests 鈥?expect PASS**

```powershell
pytest tests/test_analysis_trace_store.py -v --tb=short
```

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/core/observability/analysis_trace tests/test_analysis_trace_store.py
git commit -m "feat(trace): add AnalysisTraceStore models and SQLite+fs store"
```

---
