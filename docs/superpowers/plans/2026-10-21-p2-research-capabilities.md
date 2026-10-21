# P2 Research Capabilities Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a persisted job service with offset-based progress reads (first job: universe scan), a factor metadata catalog, non-authoritative IC profile evidence (cross-horizon decay half-life + value percentiles), and read-only multi-dimension trade attribution views.

**Architecture:** `application/jobs/` is a generic SQLite-backed job store plus an asyncio runner keyed by job kind. The API registers kinds (the universe scan reuses the existing analyze-all logic, extracted into a coroutine). The frontend polls `GET /api/jobs/{id}?offset=` with a tested poll helper. Factor metadata lives in `layer2_factor/catalog.py`. IC profile math lives in `layer2_factor/ic_profile.py` and surfaces only through the existing `FactorReport` (`sf factor report`, `GET /factor/report`); a guard test proves no claim or gate code reads it. Attribution reads the existing EvaluationLedger (`live_alpha` = execution truth, `paper_alpha` = paper) and never mixes the two.

**Tech Stack:** Python 3.11, sqlite3, pydantic v2, FastAPI, pytest; React 19 + TS, Vitest.

**Spec:** Report §3 B1/B3/B4/B5, §5 P2 (`C:\Users\LBW_R\AppData\Local\Temp\claude\d--SigForge\5f73b368-08f6-4163-b1d9-8a7f3cfa6adc\scratchpad\HAA-vs-SigForge-report.md`).

**Scope delta vs. report:**
- P2-1 "analyze-all 改为提交作业" becomes "add `POST /api/jobs/universe-scan` and move the React scan onto it". `GET /api/decision/pipeline/analyze-all` stays as is for compatibility (golden unchanged for that path). `/api/simulation/run` is not wrapped (YAGNI; it returns quickly).
- P2-3 "持续性因子返回 -1" is kept literally (`half_life_hours = -1.0`). With today's `factor_lab.forward_horizons: [4h, 1d]` there are only two horizons, so the half-life is `None` with reason `INSUFFICIENT_HORIZONS`. Extending horizons is a config decision left to the user; this plan does not change config.
- P2-4 "by-factor": fills carry no factor tag, so that endpoint returns `available: false, reason: "NO_FACTOR_TAG_ON_FILLS"`. It is not inferred.

## Global Constraints

- Frozen Zone zero diff: `src/sigforge/layer5_execution/`, `src/sigforge/core/config/binance_env.py`, `src/sigforge/core/secrets/`, `src/sigforge/application/live_preflight.py`, `config/small_live/`, `config/soak_demo/`.
- No changes to thresholds/gates (22/50/200/35/3, `PRODUCTION_MIN_EDGE_BPS`) or to `config/*.yaml`.
- New evidence fields are non-authoritative: no claim/qualification/certification/promotion/gate code may read `horizon_decay`, `value_percentiles` or `horizon_half_life` (guard test in Task 5).
- Truth separation: attribution never merges `live_alpha` and `paper_alpha`; every response names its truth (`execution` | `paper`); no records → metrics `null` + `source`, never zero-filled.
- Every external-surface change regenerates golden (`python scripts/dev/regen_characterization_golden.py`) and the commit body lists new routes.
- Job routes: all of `/api/jobs` requires the API key, including GET (add `"/api/jobs"` to `_SENSITIVE_READ_PREFIXES` in `src/sigforge/api/auth.py`).
- Constants: `JOB_DB_NAME = "jobs.db"`; job id = `uuid4().hex`; poll defaults `intervalMs = 1000`, `maxDurationMs = 600000`, `MAX_CONSECUTIVE_404 = 3`, `MAX_NETWORK_RETRIES = 5`; `MIN_PERCENTILE_SAMPLES = 20`; `MIN_DECAY_HORIZONS = 3`.
- Tests use `tmp_path`, injected clocks and fake handlers; never real `.env`, wall clock or network.
- Git: worktree branch `feat/haa-borrow`; explicit-path staging; English conventional commits with the harness co-author trailer.

## Review Focus

1. Server restarts while a job is running → after restart the job reads `failed` with error `INTERRUPTED_BY_RESTART`, never stuck `running`. Pinned in Task 1 (`recover_interrupted`) and Task 2 (startup hook).
2. Two universe scans submitted at once → the second returns the first's job if the idempotency key matches; otherwise it is accepted and then fails with `SCAN_IN_PROGRESS`. It never runs two scans concurrently. Pinned in Task 2.
3. Client polls an unknown/expired job id → 404, and the frontend helper reports `lost` after 3 consecutive 404s instead of spinning. Pinned in Task 3.
4. Factor IC with an opposite sign at different horizons → half-life `None`, reason `SIGN_FLIP`, not a bogus positive half-life. Pinned in Task 5.
5. Attribution where some records lack `pnl_usdt` → `total_pnl_usdt` is `null` (fail-closed). It is not the sum of the known ones. Pinned in Task 6.

---

### Task 1: Job store and service

**Files:**
- Create: `src/sigforge/application/jobs/__init__.py`, `src/sigforge/application/jobs/store.py`, `src/sigforge/application/jobs/service.py`
- Test: `tests/test_job_store.py`, `tests/test_job_service.py`

**Interfaces:**
- Produces (`store.py`):
  - `JobStatus = Literal["queued", "running", "completed", "failed"]`
  - `class JobRecord(BaseModel): job_id: str; kind: str; status: JobStatus; params: dict; idempotency_key: str | None; created_at: datetime; started_at: datetime | None = None; finished_at: datetime | None = None; result: dict | None = None; error: str | None = None`
  - `class JobEvent(BaseModel): seq: int; at: datetime; data: dict`
  - `class JobStore: __init__(self, path: Path)` (creates tables `jobs`, `job_events`; `UNIQUE(kind, idempotency_key)`); `create(kind, params, idempotency_key, now) -> JobRecord` (returns the existing record on a repeated non-null key for the same kind); `mark_running(job_id, now)`; `append_event(job_id, data, now) -> int` (seq starts at 0); `complete(job_id, result, now)`; `fail(job_id, error, now)`; `get(job_id) -> JobRecord | None`; `events(job_id, offset: int) -> list[JobEvent]`; `list_recent(limit: int = 20) -> list[JobRecord]`; `recover_interrupted(now) -> int` (queued|running → failed, error `INTERRUPTED_BY_RESTART`)
- Produces (`service.py`):
  - `JobHandler = Callable[[dict, Callable[[dict], None]], Awaitable[dict]]` (params, emit) → result
  - `class UnknownJobKind(ValueError)`
  - `class JobService: __init__(self, store: JobStore, handlers: dict[str, JobHandler], clock: Callable[[], datetime])`; `submit(kind, params, idempotency_key=None) -> JobRecord` (raises `UnknownJobKind`); `async run(job_id) -> JobRecord` (no-op returning the record if not `queued`; mark running → handler → complete; handler exception → fail with `"<ExcType>: <msg>"`)

- [ ] **Step 1: Failing tests**
  - store: create/get round-trip; repeated idempotency key → same job_id; same key different kind → different jobs; events offset slicing (`events(id, 2)` returns seq ≥ 2); reopening a new `JobStore` on the same path sees prior jobs (restart persistence); `recover_interrupted` flips queued/running → failed with `INTERRUPTED_BY_RESTART` and leaves completed alone; `get("nope")` → None
  - service: submit unknown kind → `UnknownJobKind`; run with handler that emits 3 events and returns `{"n": 3}` → completed, 3 events, result; handler raising `RuntimeError("boom")` → failed `"RuntimeError: boom"`; calling `run` twice → handler invoked once
- [ ] **Step 2: Run** `python -m pytest -q -p no:cacheprovider tests/test_job_store.py tests/test_job_service.py` → FAIL
- [ ] **Step 3: Implement** with stdlib `sqlite3` (one connection per call, like `layer7_evolution/ledger.py`); JSON columns via `json.dumps(..., ensure_ascii=False)`
- [ ] **Step 4: Run** → PASS; `ruff check src/sigforge/application/jobs tests/test_job_store.py tests/test_job_service.py`
- [ ] **Step 5: Commit** → `feat(application): persisted job store and async job service`

### Task 2: Universe-scan job and `/api/jobs` routes

**Files:**
- Modify: `src/sigforge/api/bridge_pipeline.py` — extract the body of `bridge_decision_pipeline_analyze_all` after parameter parsing into `async def run_universe_scan(app, *, timeframe, balance, limit, budget, on_progress: Callable[[dict], None] | None = None) -> dict` (same result dict, same `_SCAN_STATE` single-flight; raises `ScanInProgress(RuntimeError)` instead of returning 429 when busy). The GET handler calls it and maps `ScanInProgress` → the existing 429 body. `on_progress` is called once per finished symbol with `{"symbol", "ok": bool, "done": i, "total": n}`.
- Create: `src/sigforge/api/bridge_jobs.py`
- Modify: `src/sigforge/api/frontend_bridge.py` (`mount_frontend` includes the jobs router and registers a startup hook calling `store.recover_interrupted`)
- Modify: `src/sigforge/api/auth.py` (`"/api/jobs"` in `_SENSITIVE_READ_PREFIXES`)
- Modify: golden via regen script
- Test: `tests/test_bridge_jobs.py`

**Interfaces:**
- Consumes: Task 1.
- Produces routes (all need the key):
  - `POST /api/jobs/universe-scan` body `{timeframe?, targetAccountBalance?, limit?, timeBudgetSec?, idempotency_key?}` → validated with the same parsers as analyze-all (422 on bad input) → `202 {"job": JobRecord}`; schedules `asyncio.create_task(service.run(job_id))`
  - `GET /api/jobs/{job_id}?offset=0` → `{"job": JobRecord, "events": [JobEvent], "next_offset": int}`; 404 `JOB_NOT_FOUND`; 422 on negative offset
  - `GET /api/jobs?limit=20` → `{"jobs": [JobRecord]}`
  - service built lazily per app on `request.app.state.sf.data_dir / JOB_DB_NAME` (501 `JOB_STORE_DATA_DIR_MISSING` without data_dir); tests override via `app.dependency_overrides[get_job_service]`

- [ ] **Step 1: Failing tests** (pattern of `tests/test_frontend_bridge_contract.py` + `install_api_auth`): no key → 401 on all three; submit with fake `universe-scan` handler (override) → 202 then GET after `await asyncio.sleep(0)`/polling the TestClient until completed → events + result; repeated idempotency key → same job_id; unknown id → 404; offset pagination returns `next_offset`; `ScanInProgress` raised by handler → job `failed` with `ScanInProgress: …`; GET analyze-all unchanged (existing tests still pass)
- [ ] **Step 2: Run** `python -m pytest -q -p no:cacheprovider tests/test_bridge_jobs.py` → FAIL
- [ ] **Step 3: Implement**; run `python scripts/dev/regen_characterization_golden.py`; review the diff (3 new routes; no other change)
- [ ] **Step 4: Run** `python -m pytest -q -p no:cacheprovider tests/test_bridge_jobs.py tests/test_api_auth.py tests/test_api_write_auth.py tests/characterization` plus any existing analyze-all tests (`grep -rl analyze-all tests`) → PASS
- [ ] **Step 5: Commit** (include golden) → `feat(api): universe-scan as a persisted job with offset progress reads` (body lists the 3 routes)

### Task 3: Frontend job polling for the universe scan

**Files:**
- Create: `frontend/src/utils/jobs.ts`
- Test: `frontend/src/utils/__tests__/jobs.test.ts`
- Modify: wherever `runUniverseScan` lives (context or hook; locate by name) and `frontend/src/components/UniverseScannerView.tsx` (progress display only)

**Interfaces:**
- Produces:
  - `export interface JobRecord { job_id: string; kind: string; status: 'queued'|'running'|'completed'|'failed'; result: Record<string, unknown> | null; error: string | null }` and `JobEvent { seq: number; at: string; data: Record<string, unknown> }`
  - `export async function submitJob(kind: string, body: object): Promise<{ ok: true; job: JobRecord } | { ok: false; status: number; detail: string }>`
  - `export async function pollJob(jobId: string, opts: { onEvents?: (e: JobEvent[]) => void; intervalMs?: number; maxDurationMs?: number; fetchFn?: typeof apiFetch; sleep?: (ms: number) => Promise<void>; now?: () => number }): Promise<{ status: 'completed' | 'failed' | 'lost' | 'timeout' | 'network_error'; job?: JobRecord; error?: string }>` — advances `offset` with `next_offset`; 3 consecutive 404 → `lost`; network errors retried with exponential backoff (1 s base) up to 5 → `network_error`; elapsed > maxDuration → `timeout`
  - Context: `runUniverseScan` keeps its signature; it submits `universe-scan`, polls, and on `completed` applies `job.result` exactly as it applied the old analyze-all response; additive context field `universeScanProgress: { done: number; total: number } | null`

- [ ] **Step 1: Failing test** with injected `fetchFn`/`sleep`/`now`: completed after two polls with events delivered in order and offset advancing; failed job → `failed` with error; 404×3 → `lost`; 2 network errors then success → completed; 6 network errors → `network_error`; elapsed beyond max → `timeout`
- [ ] **Step 2: Run** `cd frontend; npx vitest run src/utils/__tests__/jobs.test.ts` → FAIL
- [ ] **Step 3: Implement** helper + wire `runUniverseScan` + progress text `扫描进度 {done}/{total}` in UniverseScannerView
- [ ] **Step 4: Run** `npm test; npm run build`; `python -m pytest -q -p no:cacheprovider tests/characterization` (P1 contract test must see the new `/api/jobs` calls in golden) → PASS
- [ ] **Step 5: Commit** → `feat(frontend): run the universe scan as a polled job`

### Task 4: Factor metadata catalog

**Files:**
- Create: `src/sigforge/layer2_factor/catalog.py`
- Modify: `src/sigforge/api/app.py` (new root route `GET /factor/registry` next to the other `/factor/*` routes; API key like all root routes)
- Modify: `tests/characterization/_surface.py` (`"/factor/registry"` in `OFFLINE_GET_PATHS`) + golden regen
- Test: `tests/test_factor_catalog.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class FactorMeta: factor_id: str; category: str; description: str; inputs: tuple[str, ...]; formula: str; unit: str` and `FACTOR_CATALOG: dict[str, FactorMeta]`; `def catalog_rows() -> list[dict]` (sorted by `factor_id`); route returns `{"factors": catalog_rows(), "source": "layer2_factor.catalog"}`
- Content rule: one entry per id in `ALL_FACTOR_IDS` (`layer2_factor/registry.py`); `category` = the `FACTOR_SETS` key that contains the id; `description`/`formula`/`inputs` are written from the actual compute code (technical in `registry.compute_technical`, derivatives in `compute_derivatives`, onchain/news functions, orderbook/trades/graph modules) — Chinese description, formula in plain notation, `unit` e.g. `ratio`, `pct`, `zscore`, `bps`, `count`

- [ ] **Step 1: Failing tests**: catalog keys == `set(ALL_FACTOR_IDS)`; each `category` matches its `FACTOR_SETS` membership; no empty `description`/`formula`/`unit`/`inputs`; `catalog_rows()` sorted; API with key → 200 and 32 rows; without key → 401
- [ ] **Step 2: Run** `python -m pytest -q -p no:cacheprovider tests/test_factor_catalog.py` → FAIL
- [ ] **Step 3: Implement** catalog (read each compute site), route, golden regen (expect `GET /factor/registry` in api_routes and one probe entry)
- [ ] **Step 4: Run** `python -m pytest -q -p no:cacheprovider tests/test_factor_catalog.py tests/characterization` → PASS
- [ ] **Step 5: Commit** (include golden) → `feat(factor): metadata catalog for every registered factor`

### Task 5: IC profile evidence on the factor report

**Files:**
- Create: `src/sigforge/layer2_factor/ic_profile.py`
- Modify: `src/sigforge/layer2_factor/schema.py` (`FactorReport` gains `horizon_decay: HorizonDecay | None = None`, `value_percentiles: dict[str, float] | None = None`; new model `HorizonDecay`)
- Modify: `src/sigforge/layer2_factor/research.py` (`build_factor_report` gains `decay_horizons: list[str] | None = None`; computes IC mean per horizon via the non-saving `_ic_series`, then `horizon_half_life`; percentiles from the factor's panel values over the same timestamps)
- Modify: callers that build reports (`cli/factor.py` report command, `api/app.py` `/factor/report`) to pass `decay_horizons=settings.factor_lab.forward_horizons`
- Test: `tests/test_ic_profile.py`, `tests/test_ic_profile_non_authoritative.py`

**Interfaces:**
- Produces:
  - `class HorizonDecay(BaseModel): half_life_hours: float | None; points: int; ic_by_horizon: dict[str, float]; reason: str | None = None` (`half_life_hours == -1.0` ⇔ persistent/non-decaying)
  - `def horizon_hours(h: str) -> float` (`^\d+[mhd]$`; `ValueError` otherwise)
  - `def horizon_half_life(ic_by_horizon: dict[str, float]) -> HorizonDecay` — needs ≥ `MIN_DECAY_HORIZONS` finite non-zero ICs else reason `INSUFFICIENT_HORIZONS`; mixed signs → reason `SIGN_FLIP`; least-squares fit of `ln|IC| = a − λ·t`; `λ ≤ 0` → `-1.0`; else `ln 2 / λ`
  - `def value_percentiles(values: list[float]) -> dict[str, float] | None` — keys `p5,p25,p50,p75,p95,min,max`; linear interpolation; `None` if fewer than `MIN_PERCENTILE_SAMPLES` finite values

- [ ] **Step 1: Failing tests** (`test_ic_profile.py`): IC = `0.1·exp(−ln2·t/8)` at t ∈ {1,4,12,24} h → half-life within 10% of 8; increasing |IC| → `-1.0`; two horizons → `None`/`INSUFFICIENT_HORIZONS`; mixed signs → `SIGN_FLIP`; `horizon_hours("1d") == 24`, `"15m" == 0.25`, `"x"` → ValueError; percentiles of 1..100 → p50 == 50.5, p5 == 5.95; 19 values → None; NaN/inf ignored
- [ ] **Step 2: Failing test** (`test_ic_profile_non_authoritative.py`): scan every `*.py` under `src/sigforge`; the identifiers `horizon_decay`, `value_percentiles`, `horizon_half_life`, `HorizonDecay` may appear only in `layer2_factor/ic_profile.py`, `layer2_factor/schema.py`, `layer2_factor/research.py`, `cli/factor.py`, `api/app.py`; assertion message lists offenders
- [ ] **Step 3: Run** both → FAIL
- [ ] **Step 4: Implement**
- [ ] **Step 5: Run** `python -m pytest -q -p no:cacheprovider tests/test_ic_profile.py tests/test_ic_profile_non_authoritative.py` plus existing factor-report tests (`grep -rl build_factor_report tests`) and `tests/characterization` → PASS (no golden change: same routes, probe paths unaffected)
- [ ] **Step 6: Commit** → `feat(factor): cross-horizon IC decay and value percentiles as non-authoritative report evidence`

### Task 6: Attribution read views

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/attribution.py` (add a pure `build_dimension_attribution`)
- Create: `src/sigforge/api/bridge_attribution.py`; Modify: `src/sigforge/api/frontend_bridge.py` (include router)
- Modify: golden via regen (`tests/characterization/_surface.py` add `"/api/attribution/by-symbol"` to `OFFLINE_GET_PATHS`)
- Test: `tests/test_dimension_attribution.py`, `tests/test_bridge_attribution.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class DimensionRow: key: str; trades: int; wins: int; win_rate: float | None; total_pnl_pct: float | None; avg_pnl_pct: float | None; total_pnl_usdt: float | None` with `to_dict()`
  - `def build_dimension_attribution(records: list[dict], *, dimension: Literal["symbol", "regime"]) -> list[DimensionRow]` — reads `record[dimension]` (empty → `"(none)"`) and `payload.pnl_pct` / `payload.pnl_usdt`; records without numeric `pnl_pct` are skipped from pnl stats but counted nowhere (report `skipped` count separately via the route); `total_pnl_usdt` is `None` if any counted record lacks numeric `pnl_usdt`; sorted by key
  - Routes (public GET like other bridge reads): `GET /api/attribution/{dimension}` for `dimension ∈ {by-symbol, by-regime, by-alpha, by-factor}`, query `kind ∈ {live_alpha, paper_alpha}` (default `live_alpha`; 422 otherwise). Response `{"dimension", "kind", "truth": "execution" | "paper", "rows": [...] | null, "total_records": int, "skipped": int, "source": str, "available": bool, "reason": str | null}`. by-alpha uses `build_alpha_attribution(records)` (no resolver). by-factor → `available: false`, `reason: "NO_FACTOR_TAG_ON_FILLS"`, `rows: null`. No ledger / no records → `available: false`, `rows: null`, reason `NO_RECORDS` / `NO_EVALUATION_LEDGER`.
  - Ledger access: `getattr(request.app.state.sf, "evaluation_ledger", None)`; else read-only sqlite on `data_dir / "sigforge_evaluation.db"` if the file exists (`?mode=ro` URI, never creates the file); else `NO_EVALUATION_LEDGER`.

- [ ] **Step 1: Failing tests**: pure function — two symbols, wins/win_rate correct; one record missing `pnl_usdt` → that bucket's `total_pnl_usdt is None`; regime empty → `"(none)"`; no numeric pnl → excluded. Route — empty tmp data_dir → `available false`, `NO_EVALUATION_LEDGER`, file still absent afterwards; seeded ledger (use `EvaluationLedger(tmp/…)` to append) with `live_alpha` and `paper_alpha` records → `kind=live_alpha` returns only live rows with `truth: "execution"`, `paper_alpha` only paper with `truth: "paper"`; by-factor → `NO_FACTOR_TAG_ON_FILLS`; bad kind → 422
- [ ] **Step 2: Run** → FAIL
- [ ] **Step 3: Implement**; golden regen (4 routes + probe)
- [ ] **Step 4: Run** `python -m pytest -q -p no:cacheprovider tests/test_dimension_attribution.py tests/test_bridge_attribution.py tests/characterization` → PASS; governance `architecture_boundary` PASS
- [ ] **Step 5: Commit** (include golden) → `feat(api): read-only trade attribution by symbol, regime and alpha with truth labels`

### Task 7: Attribution view in the research workbench

**Files:**
- Create: `frontend/src/components/AttributionView.tsx`, `frontend/src/utils/attribution.ts`
- Modify: `frontend/src/utils/routes.ts` (`research` SUBS gains `'attribution'`), `frontend/src/App.tsx` (render it under research)
- Test: `frontend/src/utils/__tests__/attribution.test.ts` (+ routes round-trip test covers the new sub automatically)

**Interfaces:**
- Produces: `export interface AttributionResponse` mirroring Task 6; `export function formatCell(v: number | null | undefined, kind: 'pct' | 'usdt' | 'ratio' | 'int'): string` (`null`/`undefined`/non-finite → `"--"`); `export async function fetchAttribution(dimension, kind)` via `apiFetch`.
- View: kind toggle labelled `真实成交（execution truth）` / `Paper（非经济真相）` — never a combined view; three tables (symbol, regime, alpha) + a by-factor notice `未接线：成交记录无因子标签`; `available: false` renders the `reason`; footer `只读归因，不参与任何门禁或授权。`

- [ ] **Step 1: Failing test**: `formatCell(null,'pct') === '--'`, `formatCell(0.0123,'pct') === '1.23%'`, `formatCell(NaN,'usdt') === '--'`, `formatCell(12.3456,'usdt') === '12.35'`, `formatCell(3,'int') === '3'`
- [ ] **Step 2: Run** `cd frontend; npx vitest run src/utils/__tests__/attribution.test.ts` → FAIL
- [ ] **Step 3: Implement** helpers, view, route sub-tab
- [ ] **Step 4: Run** `npm test; npm run build`; `python -m pytest -q -p no:cacheprovider tests/characterization` (contract test sees `/api/attribution/*` in golden) → PASS
- [ ] **Step 5: Commit** → `feat(frontend): truth-labelled attribution view in the research workbench`

### Exit check

- [ ] `python -m pytest -q -p no:cacheprovider tests/test_job_store.py tests/test_job_service.py tests/test_bridge_jobs.py tests/test_factor_catalog.py tests/test_ic_profile.py tests/test_ic_profile_non_authoritative.py tests/test_dimension_attribution.py tests/test_bridge_attribution.py tests/characterization tests/governance` → pass
- [ ] `cd frontend; npm test; npm run build` → pass
- [ ] Governance check: every check except `governance_state` PASS; Frozen Zone and `config/` diff vs base empty
