# P1 Frontend Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the React frontend shareable URLs, a decomposed state layer that stops polling when hidden, a CI-enforced contract between frontend calls and backend routes, generated request-body types, and a lightweight-charts K-line engine.

**Architecture:** Pure helpers (`utils/routes.ts`, `utils/poller.ts`, chart adapters) are unit-tested with Vitest; React wiring is verified by `tsc` + build + a manual checklist. `SigForgeContext` keeps its public `useSigForge()` shape but delegates to three hooks. Frontend↔backend drift is caught by a Python characterization test that diffs every `apiFetch` call against `tests/characterization/golden/api_routes.json`. Request bodies are typed from FastAPI's OpenAPI via `openapi-typescript`.

**Tech Stack:** React 19, TypeScript 5.7, Vite 6, Vitest 3 (added in P0), `lightweight-charts@^5.0.9`, `openapi-typescript@^7`, pytest.

**Spec:** Report §3 B6/B7, §5 P1 (`C:\Users\LBW_R\AppData\Local\Temp\claude\d--SigForge\5f73b368-08f6-4163-b1d9-8a7f3cfa6adc\scratchpad\HAA-vs-SigForge-report.md`). Depends on P0 being merged (Vitest, `safety.ts`).

**Scope delta vs. report:** P1-3 promised "replace hand-written research/governance contracts with generated types". Bridge handlers return `dict[str, Any]`, so OpenAPI response schemas are untyped; generated *response* types would be weaker than the hand-written ones. This plan therefore (a) adds a route-existence contract test (catches real drift: `ComputeInfraP4View.tsx:88` calls `GET /api/infra/p4/artifacts/{id}/verify`, which does not exist), and (b) generates *request-body* types only (`KillSwitchBody`, `IssueD7Body`, `RevokeD7Body`, `EvaluateD8Body`, `RiskScopeBody`). Response typing needs `response_model` on bridges and is out of scope. P1-2 target is relaxed from "≤400 lines" to "≤800 lines" after measuring the file (1611 lines, ~380 of seeds/types/helpers).

## Global Constraints

- Production base stays `/ui/react/` (`frontend/vite.config.ts:13`); routing must be hash-based so the backend static mount needs no change.
- `useSigForge()` return type must stay source-compatible: no component other than those named in a task may change.
- Polling cadences are unchanged while visible: backend snapshot 5000 ms, account 4000 ms, tickers 3000 ms.
- New npm dependencies limited to: `lightweight-charts@^5.0.9` (runtime), `openapi-typescript@^7` (dev).
- No backend route changes in P1 → golden files stay byte-identical.
- Git: same worktree/branch `feat/haa-borrow`; explicit-path staging; English conventional commits.

## Review Focus

1. Unknown or malformed hash (`#/foo/bar`, `#///`, empty) → lands on `trading/cockpit`, never a blank page. Pinned in Task 1.
2. Legacy deep links using old tab ids (`#/council`, `#/scorecard`) → map to the workbench the current `normalizedTab` logic picks. Pinned in Task 1.
3. Tab hidden for minutes then shown → exactly one immediate refresh, then normal cadence (no burst of queued calls). Pinned in Task 2.
4. A poll that takes longer than its interval → no overlapping in-flight calls. Pinned in Task 2.
5. Klines with gaps / duplicate timestamps / unsorted input → chart adapter sorts and de-duplicates (lightweight-charts throws on unsorted data). Pinned in Task 5.

---

### Task 1: Hash routing

**Files:**
- Create: `frontend/src/utils/routes.ts`
- Create: `frontend/src/hooks/useHashRoute.ts`
- Modify: `frontend/src/App.tsx:40-130` (replace the four `useState` tab hooks and `normalizedTab`)
- Test: `frontend/src/utils/__tests__/routes.test.ts`

**Interfaces:**
- Produces:
  - `export type Workbench = 'trading' | 'research' | 'models' | 'governance' | 'data-layers' | 'settings'`
  - `export interface AppRoute { tab: Workbench; sub: string | null }`
  - `export const DEFAULT_SUB: Record<Workbench, string | null>` = `{trading:'cockpit', research:'evidence', governance:'simulation', models:null, 'data-layers':null, settings:null}`
  - `export const SUBS: Record<Workbench, readonly string[]>` = trading `cockpit|scanner|council|execution`, research `evidence|lifecycle|radar`, governance `simulation|audit|scorecard`, others `[]`
  - `export function parseRoute(hash: string): AppRoute` / `export function formatRoute(r: AppRoute): string` (format `#/<tab>` or `#/<tab>/<sub>`)
  - `export function useHashRoute(): [AppRoute, (r: AppRoute) => void]` — listens to `hashchange`; setter writes `window.location.hash`

- [ ] **Step 1: Failing test** `routes.test.ts`:
  - `parseRoute('')`, `parseRoute('#/nope')`, `parseRoute('#///')` → `{tab:'trading', sub:'cockpit'}`
  - `parseRoute('#/research/lifecycle')` → `{tab:'research', sub:'lifecycle'}`
  - `parseRoute('#/research/bogus')` → `{tab:'research', sub:'evidence'}`
  - `parseRoute('#/models/x')` → `{tab:'models', sub:null}`
  - legacy: `'#/overview'`→trading/cockpit, `'#/council'`→trading/council, `'#/execution'`→trading/execution, `'#/simulation'`→governance/simulation, `'#/audit'`→governance/audit, `'#/scorecard'`→governance/scorecard, `'#/radar'`→research/radar
  - round trip: for every tab and every sub in `SUBS`, `parseRoute(formatRoute(r))` deep-equals `r`
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/utils/__tests__/routes.test.ts` → FAIL.
- [ ] **Step 3: Implement** `routes.ts`, `useHashRoute.ts`; in `App.tsx` derive `activeTab/tradingSubTab/researchSubTab/governanceSubTab` from the route and replace every setter call with `setRoute(...)` (Header's `setActiveTab(tab)` → `setRoute({tab, sub: DEFAULT_SUB[tab]})`).
- [ ] **Step 4: Run** `npm test && npm run build` → PASS.
- [ ] **Step 5: Manual check:** `npm run build && npm run preview`; open `http://localhost:3000/ui/react/#/governance/audit`, refresh → stays on Audit; browser Back returns to previous tab.
- [ ] **Step 6: Commit** → `feat(frontend): hash routing with legacy tab mapping`

### Task 2: Visibility-aware poller and context decomposition

**Files:**
- Create: `frontend/src/utils/poller.ts`, `frontend/src/hooks/usePolling.ts`
- Create: `frontend/src/hooks/useMarketFeed.ts` (moves `syncBinanceAccount`, `fetchBinanceTickers`, `fetchBinanceKlines`, their state and effects — `SigForgeContext.tsx:478-612` and the related `useEffect`s at `:698-760`)
- Create: `frontend/src/hooks/useBackendSnapshot.ts` (moves `refreshBackendData` `:613-697` and the research/simulation/model/observability/kill-switch state it fills)
- Create: `frontend/src/hooks/useExecutionDesk.ts` (moves intent/approve/reject/close/flatten/kill-switch actions, as left by P0)
- Modify: `frontend/src/context/SigForgeContext.tsx` (compose the three hooks; keep `SigForgeContextType` unchanged)
- Test: `frontend/src/utils/__tests__/poller.test.ts`

**Interfaces:**
- Produces:
  - `export interface PollerDeps { setTimeout: (fn: () => void, ms: number) => unknown; clearTimeout: (h: unknown) => void; isHidden: () => boolean; onVisibilityChange: (cb: () => void) => () => void }`
  - `export function createPoller(task: () => Promise<void>, intervalMs: number, deps: PollerDeps): { start(): void; stop(): void }` — runs `task` immediately on start, schedules the next run only after the previous promise settles, skips scheduling while hidden, runs once immediately when becoming visible.
  - `export function usePolling(task: () => Promise<void>, intervalMs: number): void` — wraps `createPoller` with `window`/`document` deps; restarts when `task` identity changes.
  - `useMarketFeed(selectedSymbol, selectedTimeframe)`, `useBackendSnapshot()`, `useExecutionDesk(deps)` each return a plain object whose fields are spread into the existing context value.

- [ ] **Step 1: Failing test** `poller.test.ts` with `vi.useFakeTimers()` and a fake `PollerDeps` (hidden flag + captured visibility callback):
  - start → task called once immediately; after 5000 ms → twice
  - task resolving after 8000 ms with interval 5000 → never two concurrent invocations (counter of in-flight ≤ 1)
  - hidden=true before the timer fires → no call for 60 s; set hidden=false and fire visibility callback → exactly one immediate call, then next at +5000
  - `stop()` → no further calls; visibility callback unsubscribed
- [ ] **Step 2: Run** `npx vitest run src/utils/__tests__/poller.test.ts` → FAIL.
- [ ] **Step 3: Implement** `poller.ts` + `usePolling.ts`.
- [ ] **Step 4: Run** test → PASS.
- [ ] **Step 5: Move code** into the three hooks, replacing each `setInterval` with `usePolling`. Do not edit components.
- [ ] **Step 6: Verify** `npm run build && npm test` → PASS; `(Get-Content frontend/src/context/SigForgeContext.tsx).Count` ≤ 800; `git diff --stat -- frontend/src/components` → empty.
- [ ] **Step 7: Manual check:** DevTools Network, switch to another browser tab for 60 s → no `/api/*` requests; switch back → one burst of the snapshot calls, then 5 s cadence.
- [ ] **Step 8: Commit** → `refactor(frontend): split SigForgeContext into polling hooks that pause when hidden`

### Task 3: Frontend↔backend route contract test

**Files:**
- Create: `tests/characterization/test_frontend_api_contract.py`
- Modify: `frontend/src/components/ComputeInfraP4View.tsx:80-100` (remove the call to the non-existent verify route; render `校验接口未接线（后端无该路由）` and disable the button)

**Interfaces:**
- Produces: `extract_frontend_calls(src_root: Path) -> set[str]` returning `"METHOD /path"` with template expressions and `{param}` both normalised to `{}` and query strings stripped; method from a `method: '<M>'` literal inside the same `apiFetch(...)` call (balanced-paren scan), default `GET`.

- [ ] **Step 1: Failing tests**
  - `test_extractor_handles_template_and_method` on an inline sample (`tmp_path` file) containing `apiFetch(\`/api/a/${id}/b?x=1\`)` and `apiFetch('/api/c', { method: 'POST', body })` → `{"GET /api/a/{}/b", "POST /api/c"}`
  - `test_every_frontend_call_has_a_backend_route`: every extracted call ∈ normalised golden `api_routes.json`; failure message lists the missing ones
- [ ] **Step 2: Run** `pytest -q tests/characterization/test_frontend_api_contract.py` → second test FAILS listing `GET /api/infra/p4/artifacts/{}/verify`.
- [ ] **Step 3: Implement** the extractor; fix `ComputeInfraP4View.tsx`.
- [ ] **Step 4: Run** test → PASS; `npm run build` → PASS.
- [ ] **Step 5: Commit** → `test(characterization): fail when the frontend calls a route the backend lacks`

### Task 4: Generated request-body types

**Files:**
- Create: `scripts/dev/export_openapi.py` (writes `frontend/openapi.json` from the same paper app `_surface._build_app` uses; `json.dumps(indent=1, sort_keys=True)` + LF)
- Create: `frontend/openapi.json`, `frontend/src/generated/openapi.d.ts` (generated, committed)
- Modify: `frontend/package.json` (devDependency `openapi-typescript@^7`; script `"gen:api": "openapi-typescript openapi.json -o src/generated/openapi.d.ts"`)
- Create: `frontend/src/generated/bodies.ts` — `export type KillSwitchBody = components['schemas']['KillSwitchBody']` and likewise `IssueD7Body`, `RevokeD7Body`, `EvaluateD8Body`, `RiskScopeBody`
- Modify: request construction for kill switch (`useExecutionDesk.ts`), D7 issue/revoke and evaluate-d8 call sites in `SigForgeContext.tsx`/hooks to annotate bodies with these types
- Modify: `.github/workflows/ci.yml` frontend job: before build, `python scripts/dev/export_openapi.py && npm run gen:api && git diff --exit-code -- frontend/openapi.json frontend/src/generated` (job needs `actions/setup-python` + `pip install -e ".[api]"`)

- [ ] **Step 1: Generate** `python scripts/dev/export_openapi.py && cd frontend && npm i -D openapi-typescript@^7 && npm run gen:api`.
- [ ] **Step 2: Verify determinism** — run both commands again; `git diff --exit-code -- frontend/openapi.json frontend/src/generated` → clean.
- [ ] **Step 3: Annotate** the five body call sites; a deliberately wrong field (e.g. `confirm: 1`) must make `npx tsc --noEmit` fail — check once, then revert.
- [ ] **Step 4: Run** `npm run build && npm test` → PASS.
- [ ] **Step 5: Commit** → `build(frontend): generate request-body types from the FastAPI OpenAPI schema`

### Task 5: lightweight-charts engine

**Files:**
- Modify: `frontend/package.json` (`lightweight-charts@^5.0.9`)
- Create: `frontend/src/components/charts/klineAdapter.ts`
- Create: `frontend/src/components/charts/LightweightKlineChart.tsx`
- Modify: `frontend/src/components/CandleChart.tsx` (engine union becomes `'lw' | 'quant' | 'tradingview'`; default `'lw'`; persisted value `'quant'`/`'tradingview'` still honoured)
- Test: `frontend/src/components/charts/__tests__/klineAdapter.test.ts`

**Interfaces:**
- Consumes: `KlineBar` (`types/index.ts:75`), `calculateRSI`, `calculateMACD` (`utils/math.ts`)
- Produces:
  - `export function toCandles(bars: KlineBar[]): { time: UTCTimestamp; open: number; high: number; low: number; close: number }[]` — ms → seconds, ascending, de-duplicated by time (last wins), non-finite rows dropped
  - `export function toLine(times: UTCTimestamp[], values: (number | undefined)[]): { time: UTCTimestamp; value: number }[]` — drops undefined/non-finite (warm-up bars)
  - `LightweightKlineChart` props: `{ bars: KlineBar[]; decimals: number; subMode: 'rsi' | 'macd' | 'both'; rsiPeriod: number; rsiBands: [number, number]; macd: [number, number, number] }` — pane 0 candles + volume histogram, pane 1 RSI (with band price lines), pane 2 MACD (DIF, DEA, histogram), via `chart.addSeries(..., paneIndex)`; chart disposed on unmount; resize via `ResizeObserver`.

- [ ] **Step 1: Failing test** `klineAdapter.test.ts`:
  - unsorted input with a duplicate timestamp → ascending output, duplicate collapsed to the later bar, `time === timestamp/1000`
  - OHLC values equal the input for 100 random bars (seeded generator) — no rounding
  - `toLine` drops `undefined` warm-up entries and `NaN`
- [ ] **Step 2: Run** `npx vitest run src/components/charts` → FAIL.
- [ ] **Step 3: Implement** adapter, then the component; keep the existing toolbar/parameter UI in `CandleChart.tsx` and pass its state as props.
- [ ] **Step 4: Run** `npm test && npm run build` → PASS; record bundle size before/after (`dist/assets/*.js` total) in the commit body.
- [ ] **Step 5: Manual check:** BTC/USDT 1h — last candle OHLC in the lw engine equals the `quant` engine's hover readout for the same bar; switch timeframe and symbol without console errors.
- [ ] **Step 6: Commit** → `feat(frontend): lightweight-charts K-line engine as default`

### Exit check

- [ ] `pytest -q tests/characterization` → pass; golden unchanged.
- [ ] `cd frontend && npm run build && npm test` → pass.
- [ ] CI frontend job green on the branch.
