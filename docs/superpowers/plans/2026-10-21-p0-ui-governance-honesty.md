# P0 UI Governance Honesty Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The React frontend never claims a governance or execution action it did not perform: kill switch state comes from the real `SafetyStateMachine`, mainnet orders are never dispatched or "approved" in the browser, and fabricated status text is removed.

**Architecture:** Frontend-only behaviour change plus two small backend/CI fixes. Safety state is read from `GET /api/governance/kill-switch/status` and changed only via the existing `POST /api/governance/kill-switch{,/reset}` endpoints. Mainnet paths in `SigForgeContext` become explicit refusals that point to `POST /trade` / `sf trade` / `sf trade-confirm`. A Python source-guard test pins the removed fabrications; Vitest is introduced for pure TS helpers.

**Tech Stack:** React 19 + TypeScript 5.7 + Vite 6, Vitest 3, FastAPI, pytest, GitHub Actions.

**Spec:** Comparison report `C:\Users\LBW_R\AppData\Local\Temp\claude\d--SigForge\5f73b368-08f6-4163-b1d9-8a7f3cfa6adc\scratchpad\HAA-vs-SigForge-report.md` §4.2 S1/S2/S6, §5 P0 — scope widened after code reading (see "Scope delta").

**Scope delta vs. report:** Code reading found more client-side fabrications than S1: `toggleKillSwitch` only flips React state (`SigForgeContext.tsx:1309`) while a real backend kill switch exists (`frontend_bridge.py:749-786`); mainnet `closePosition` / `triggerEmergencyFlatten` call the always-403 `/api/binance/order` and still log "EMERGENCY FLATTEN EXECUTED … Reconciled with OMS truth" (`:1256-1370`); `promoteHypothesis` promotes up to `production` locally with "Verified against sealed audit evidence" (`:1372`); `CommandConsole.tsx:60-70` prints a hard-coded "Top performer: H-VOLX-01 … Sharpe 2.45" and "Ops Gate: [PASS / GO]". All are in scope.

## Global Constraints

- Frozen Zone zero diff: `src/sigforge/layer5_execution/`, `src/sigforge/core/config/binance_env.py`, `src/sigforge/core/secrets/`, `src/sigforge/application/live_preflight.py`, `config/small_live/`, `config/soak_demo/`.
- No backend route is added or removed in P0 → `tests/characterization/golden/` must stay byte-identical.
- Kill switch confirm literals are fixed by the backend: trigger `confirm="KILL_HALT"`, resume `confirm="RESUME_TRADING"`.
- Mainnet refusal copy (exact, used everywhere): `主网下单只能经后端 POST /trade（API key + D7 授权 + HITL；CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。`
- Promotion refusal copy (exact): `前端不执行晋级：晋级须经 sf alpha-lifecycle 门禁与人工批准。`
- Demo/paper fills stay a local simulated ledger; their text must say `本地模拟账本（非 OMS truth）`.
- Git: work in a worktree on branch `feat/haa-borrow` cut from `refactor/cleanup` HEAD; stage explicit paths only (`git add -- <paths>`); English conventional commits; never `git add .`/`-A`.

## Review Focus

1. Backend status endpoint unreachable (backend down / 500) → UI must show `UNKNOWN` and block new intents (fail-closed), not stay `NORMAL`. Pinned in Task 1 (`mapSafetyStatus(null)`) and Task 2 (intent blocked when `UNKNOWN`).
2. Resume rejected by backend (e.g. execution truth not verified → 422) → UI keeps `HALTED` and shows the backend `detail`, never flips locally. Pinned in Task 2 guard test (no literal `setSafetyState('NORMAL')`).
3. Backend returns `kill_switch: true` with `state: "normal"` → must render `HALTED`. Pinned in Task 1.
4. Mainnet selected while a demo position exists → close/flatten must not touch demo positions and must not call the network. Pinned in Task 3 guard test (no `/api/binance/order`).
5. Missing API key in `.env.local` → kill switch POST returns 401; UI must surface "401 Unauthorized" text, not success. Covered by Task 2 step that renders `res.status` + `detail`.

---

### Task 1: Vitest + safety-status mapping

**Files:**
- Modify: `frontend/package.json` (devDependency `vitest@^3.2.4`; scripts `"test": "vitest run"`)
- Modify: `frontend/src/types/index.ts:73` (`SafetyState = 'NORMAL' | 'DEGRADED' | 'HALTED' | 'UNKNOWN'`)
- Create: `frontend/src/utils/safety.ts`
- Test: `frontend/src/utils/__tests__/safety.test.ts`
- Modify: `.github/workflows/ci.yml` frontend job: add step `- run: npm test` after `npm run build`

**Interfaces:**
- Produces:
  - `export interface KillSwitchStatus { state: string; kill_switch: boolean; kill_armed: boolean; opens_allowed: boolean; promotion_locked: boolean; last_reason: string; last_source: string }`
  - `export function mapSafetyStatus(status: KillSwitchStatus | null): SafetyState`
  - `export function opensBlocked(state: SafetyState): boolean` (true for everything except `'NORMAL'`)
  - `export const MAINNET_EXTERNAL_ONLY: string` and `export const PROMOTION_EXTERNAL_ONLY: string` (exact copy from Global Constraints)

- [ ] **Step 1: Install vitest** — `cd frontend && npm install -D vitest@^3.2.4`; add the `test` script.
- [ ] **Step 2: Write the failing test** `safety.test.ts` (import `describe, it, expect` from `vitest`):
  - `mapSafetyStatus(null)` → `'UNKNOWN'`
  - `{state:'normal', kill_switch:false,…}` → `'NORMAL'`
  - `{state:'normal', kill_switch:true,…}` → `'HALTED'`
  - `'halted'` and `'emergency'` → `'HALTED'`; `'reducing'` and `'recovery'` → `'DEGRADED'`; `'weird'` → `'UNKNOWN'`
  - `opensBlocked('NORMAL') === false`; `opensBlocked` is true for `'DEGRADED'`, `'HALTED'`, `'UNKNOWN'`
- [ ] **Step 3: Run** `cd frontend && npm test` → FAIL (module not found).
- [ ] **Step 4: Implement** `safety.ts` per Interfaces.
- [ ] **Step 5: Run** `npm test` → PASS; `npm run build` → PASS (fix any exhaustive-switch errors the new `'UNKNOWN'` member causes by treating it like `'HALTED'` in display code).
- [ ] **Step 6: Commit** `git add -- frontend/package.json frontend/package-lock.json frontend/src/types/index.ts frontend/src/utils/safety.ts frontend/src/utils/__tests__/safety.test.ts .github/workflows/ci.yml` → `test(frontend): add vitest and fail-closed safety status mapping`

### Task 2: Kill switch backed by the real SafetyStateMachine

**Files:**
- Modify: `frontend/src/context/SigForgeContext.tsx` (state at `:389`, `refreshBackendData` `:613-697`, `toggleKillSwitch` `:1309-1328`, every `safetyState === 'HALTED'` gate at `:963, :1094`, `setSafetyState('DEGRADED')` in flatten)
- Modify: `frontend/src/components/Header.tsx:270-283` (button) + new confirm modal in the same file
- Test: `tests/characterization/test_frontend_governance_honesty.py` (new)

**Interfaces:**
- Consumes: `mapSafetyStatus`, `opensBlocked`, `KillSwitchStatus` (Task 1)
- Produces (context type, replacing `toggleKillSwitch`):
  - `killSwitchStatus: KillSwitchStatus | null`
  - `engageKillSwitch(reason: string): Promise<{ ok: boolean; error?: string }>` → `POST /api/governance/kill-switch` body `{reason, operator: 'react-ui', confirm: 'KILL_HALT'}`
  - `resumeTrading(reason: string): Promise<{ ok: boolean; error?: string }>` → `POST /api/governance/kill-switch/reset` body `{reason, operator: 'react-ui', confirm: 'RESUME_TRADING'}`
  - both refresh status after the call; on non-2xx return `error = \`${res.status} ${detail}\``

- [ ] **Step 1: Write the failing guard test** `test_frontend_governance_honesty.py` with helper `_frontend_sources() -> dict[Path, str]` reading every `*.ts`/`*.tsx` under `frontend/src` (UTF-8). Tests:
  - `test_kill_switch_uses_backend_endpoints`: `"/api/governance/kill-switch/status"`, `"/api/governance/kill-switch"` and `"/api/governance/kill-switch/reset"` each appear in `SigForgeContext.tsx`
  - `test_safety_state_never_set_by_literal`: regex `setSafetyState\(\s*'(NORMAL|HALTED|DEGRADED)'` matches nowhere
- [ ] **Step 2: Run** `pytest -q tests/characterization/test_frontend_governance_honesty.py` → FAIL.
- [ ] **Step 3: Implement** — fetch status inside `refreshBackendData` (same 5 s cadence) and set `safetyState = mapSafetyStatus(json | null)`; replace all `=== 'HALTED'` gates with `opensBlocked(safetyState)`; delete `toggleKillSwitch` and the flatten's `setSafetyState('DEGRADED')`; Header button opens a modal with a required reason `<textarea>` (submit disabled while empty), calls `engageKillSwitch`/`resumeTrading` depending on `safetyState`, and shows the returned `error` inline; show an `UNKNOWN` badge when status is null.
- [ ] **Step 4: Run** guard test → PASS; `cd frontend && npm run build && npm test` → PASS.
- [ ] **Step 5: Manual check** (record in PR text): `sf serve` + `npm run dev`; engage with reason → header shows HALTED after refresh and `GET /api/governance/kill-switch/status` shows `state:"halted"`; stop the API → badge shows UNKNOWN and "draft intent" is blocked.
- [ ] **Step 6: Commit** paths above → `fix(frontend): drive kill switch from the backend safety state machine`

### Task 3: Remove fabricated HITL, mainnet dispatch and false status text

**Files:**
- Modify: `frontend/src/context/SigForgeContext.tsx` (`generateTradeIntent` `:961-1086`, `approveIntent` `:1089-1234`, `closePosition` `:1256-1307`, `triggerEmergencyFlatten` `:1331-1370`, `promoteHypothesis` `:1372-1404`)
- Modify: `frontend/src/types/index.ts:156-186` (drop `approvalId`, `approvalExpiresAt` from `TradeIntent`)
- Modify: `frontend/src/components/ExecutionPanel.tsx` (HITL banner `:570-640`, `handleApprove` `:222`)
- Modify: `frontend/src/components/CommandConsole.tsx:60-75`
- Modify: `frontend/src/components/AlphaScorecardView.tsx:358` (promote button)
- Test: `tests/characterization/test_frontend_governance_honesty.py` (extend)

**Interfaces:**
- Consumes: `MAINNET_EXTERNAL_ONLY`, `PROMOTION_EXTERNAL_ONLY` (Task 1)
- Produces: `approveIntent` for `environment === 'mainnet'` returns `{ success: false, error: MAINNET_EXTERNAL_ONLY }` with no network call; `promoteHypothesis(hypoId)` keeps its signature, mutates nothing, logs `PROMOTION_EXTERNAL_ONLY` at level `WARN`.

- [ ] **Step 1: Extend the guard test**
  - `test_no_browser_order_dispatch`: `"/api/binance/order"` appears in no frontend source
  - `test_no_fabricated_approval_token`: regex `appr-\$\{Math\.random` matches nowhere
  - `test_no_fabricated_status_text`: none of `"HITL token verified"`, `"Verified against sealed audit evidence"`, `"Outcome routed to L7 Evolution ledger"`, `"Reconciled with OMS truth"`, `"[PASS / GO]"`, `"Sharpe 2.45"`, `"H-VOLX-01"` appear
  - `test_refusal_copy_present`: the exact `MAINNET_EXTERNAL_ONLY` string from Global Constraints is in `frontend/src/utils/safety.ts`
- [ ] **Step 2: Run** guard test → FAIL on the new tests.
- [ ] **Step 3: Implement**
  - `generateTradeIntent`: no `approvalId`; `strategySource` fallback `'manual'`; audit text says `待人工确认（${environment === 'mainnet' ? '主网：仅后端 /trade' : '本地模拟账本（非 OMS truth）'}）`
  - `approveIntent`: mainnet → early refusal (Interfaces); demo/paper path unchanged except log text `本地模拟账本（非 OMS truth）成交：…`
  - `closePosition` / `triggerEmergencyFlatten`: mainnet → audit `ERROR` with `MAINNET_EXTERNAL_ONLY`, no position mutation, no network; demo → clear local positions with text `已清空本地模拟仓位 N 笔（非 OMS truth）`
  - `ExecutionPanel`: for mainnet intents hide Approve, render `MAINNET_EXTERNAL_ONLY`; remove the `TOKEN:` line
  - `CommandConsole`: `alpha-report` prints only counts derived from `hypotheses`; `ops-gate` prints current `safetyState` and `运行 python -m sigforge.governance check 获取门禁结论`; `trade` text says `已起草 TradeIntent（未审批）`
  - `AlphaScorecardView`: button label `晋级要求`, `title={PROMOTION_EXTERNAL_ONLY}`
- [ ] **Step 4: Run** guard test → PASS; `npm run build && npm test` → PASS.
- [ ] **Step 5: Commit** → `fix(frontend): stop fabricating HITL approval, mainnet dispatch and gate status`

### Task 4: Constant-time API key comparison

**Files:**
- Modify: `src/sigforge/api/auth.py:63`
- Test: `tests/test_api_auth.py` (append)

- [ ] **Step 1: Write the failing test** `test_api_key_compared_in_constant_time(tmp_path, monkeypatch)`: spy wraps `sigforge.api.auth.hmac.compare_digest`; a request with `X-API-Key: API_KEY` returns 200 and the spy was called with `(API_KEY.encode(), API_KEY.encode())`.
- [ ] **Step 2: Run** `pytest -q tests/test_api_auth.py::test_api_key_compared_in_constant_time` → FAIL (`hmac` not imported).
- [ ] **Step 3: Implement** `import hmac`; reject when `not self._api_key or not hmac.compare_digest(token.encode(), self._api_key.encode())`.
- [ ] **Step 4: Run** `pytest -q tests/test_api_auth.py tests/test_api_write_auth.py` → PASS; `python -m sigforge.governance check --format json` → `security_boundary` PASS.
- [ ] **Step 5: Commit** → `fix(api): compare API keys in constant time`

### Task 5: CI on the default branch

**Files:**
- Modify: `.github/workflows/ci.yml:3-6`, `.github/workflows/governance.yml:3-6` → `branches: [integrated, main, master]`

- [ ] **Step 1: Edit** both triggers.
- [ ] **Step 2: Verify** `python -c "import yaml,sys;[print(f, yaml.safe_load(open(f))[True]['push']['branches']) for f in sys.argv[1:]]" .github/workflows/ci.yml .github/workflows/governance.yml` prints `['integrated', 'main', 'master']` twice (PyYAML parses `on` as `True`).
- [ ] **Step 3: Commit** → `ci: run CI and governance on pushes to integrated`
- [ ] **Step 4 (after merge, human):** confirm a push to `integrated` shows CI + governance runs in Actions.

### Exit check (whole plan)

- [ ] `pytest -q tests/characterization tests/governance tests/test_api_auth.py tests/test_api_write_auth.py` → all pass, golden unchanged (`git diff --exit-code tests/characterization/golden`).
- [ ] `cd frontend && npm run build && npm test` → pass.
- [ ] `git diff --stat refactor/cleanup -- src/sigforge/layer5_execution src/sigforge/core/secrets src/sigforge/core/config/binance_env.py src/sigforge/application/live_preflight.py config/small_live config/soak_demo` → empty.
