# Master Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Bring the local `integrated` branch to parity with `origin/master` (d354d8e): port master's React frontend (master is authoritative for the frontend) and back every endpoint it calls with real, read-only Python services on the FastAPI bridge, plus the Controlled Simulation 4-step redesign and removal of fake market data.

**Architecture:** The bridge adopts master's response contracts (field names from `origin/master:src/server/routes/api.ts` + services) for every route the master frontend consumes, so master's component code can be used almost verbatim. New routes live in new router modules mounted by `mount_frontend`, not in the already-large `frontend_bridge.py`. Where master returns seeded/mock/heuristic values, the bridge returns `null` (or an empty list) plus a `source` marker and the UI renders "--".

**Tech Stack:** Python 3.11 / FastAPI / pydantic (backend), React 19 + Vite 6 + Tailwind 4 (frontend), pytest + TestClient, `npm run build` (tsc + vite).

**Spec:** owner decisions 2026-10-20 (scope A + B1–B8 + D1 + D4; scanner = master version on pipeline data; account read-only allowed; MACD = industry standard). Gap analysis: section 9 of `docs/refactor/REFACTOR-2026-10.md` (to be written at the end).

## Global Constraints

- Frozen Zone zero-diff: `src/sigforge/layer5_execution/`, `src/sigforge/core/config/binance_env.py`, `src/sigforge/core/secrets/`, `src/sigforge/application/live_preflight.py`, `config/small_live/`, `config/soak_demo/`.
- Never port: master `POST /binance/order` real-order path, `/binance/credentials`, `setLeverage`, position-mode changes, any real-venue simulation. `POST /api/binance/order` stays 403.
- No fabricated data: no seeded benchmark numbers, no `tanh` inference, no fake e-mail success, no heuristic `grossEdgeBps` (+15 constant), no `Math.random` market data.
- Bridge GETs are public except sensitive reads (`/api/binance/account`, `/api/binance/test-connection`), which require the API key. All writes require the key (already enforced by `api/auth.py`).
- MACD: industry standard (Appel / TradingView / TA-Lib): DIF = EMA12 − EMA26, DEA = EMA9(DIF), histogram = DIF − DEA (not ×2), EMA seeded with SMA, warm-up bars undefined. Use `frontend/src/utils/math.ts` `calculateMACD`/`calculateRSI`.
- Keep local adaptations: `apiFetch` for every backend call, DataLayers view + tab, SMTP port positive-int clamp.
- `ruff check src tests` clean; `cd frontend && npm run build` passes; characterization goldens regenerated (`python scripts/dev/regen_characterization_golden.py`) and the diff limited to the intended surface changes.
- Stage explicit paths only; English conventional commits ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Analyze endpoints must never publish a TradeIntent or place orders (`publish_trade_intent=False`; assert no intent rows written).
2. Account/test-connection must only use allowlisted read-only signed endpoints; missing credentials → `authenticated:false` + reason, never an exception or fake balance.
3. Simulation run must only ever use `FakeExchange` (assert the exchange type in a test); missing chain data → explicit error.
4. Null-valued fields (grossEdgeBps, tier counts we cannot compute) must render as "--" in the UI, never `NaN`/`0`/a hard-coded fallback like `24.5`.
5. Offline/no-network: market endpoints return their documented error shape within the HTTP timeout instead of hanging.

---

## Wave 1 (parallel, isolated worktrees)

### Task W1-A: decision pipeline + simulation backend (B1, D1-backend)

**Files:**
- Create: `src/sigforge/api/bridge_pipeline.py` (router: `GET|POST /api/decision/pipeline/analyze`, `GET /api/decision/pipeline/analyze-all`)
- Create: `src/sigforge/api/bridge_simulation.py` (router: `POST /api/simulation/run`, `POST /api/simulation/execute` alias, `GET /api/simulation/p2/ledger-state`, `GET /api/simulation/p2/wal-records`)
- Modify: `src/sigforge/api/frontend_bridge.py` (remove the 501 stubs these replace; `mount_frontend` includes the new routers)
- Test: `tests/test_bridge_pipeline.py`, `tests/test_bridge_simulation.py`

**Interfaces:**
- Response contract = master `DecisionPipelineService.analyzeSymbol` / `analyzeAllSymbols` (`git show origin/master:src/server/services/DecisionPipelineService.ts`) and master `SimulationService` + `PersistentLedgerService` shapes.
- Backing: `AnalyzeService(app).analyze(symbol, timeframe=..., publish_trade_intent=False)` (`application/factory.py:1390`); `run_simulation(scenario=..., spec=...)` (`application/production_simulation/chain.py:428`), `SimulationRunStore`.
- `grossEdgeBps`: real alpha-gate edge if the analysis carries one, else `null`. Leverage suggestion may use master's volatility-percentile tiers (2/3/5/6x) but is labelled advisory (`leverageAdvisory: true`).
- analyze-all: symbols from `UniverseService` (limit param, default 10, max 50), bounded concurrency, per-symbol failures reported, overall time budget.

- [ ] Write tests: analyze returns master fields with `success:true`; HOLD consensus maps to `executionIntent:null` or side HOLD per master; no TradeIntent persisted; analyze-all respects limit and reports per-symbol errors; simulation run uses FakeExchange only and persists a SimulationRun; ledger-state/wal-records list persisted runs; all writes 401 without key (create_app path).
- [ ] Implement routers; run focused tests; ruff.
- [ ] Commit `feat(api): back decision-pipeline and controlled-simulation bridge routes with real services`.

### Task W1-B: market data, leverage brackets, read-only account (B2, B3, B4)

**Files:**
- Modify: `src/sigforge/api/frontend_bridge.py` (`/binance/tickers`, `/binance/klines`, `/binance/funding-rates`, `/binance/symbols`, `/binance/symbols/stats`, `/binance/exchange-info`, `/binance/spec/{symbol}`, `/binance/leverage-brackets`, `/binance/account`, `/binance/test-connection`)
- Modify: `src/sigforge/api/auth.py` (sensitive GETs require key)
- Create (if master tiers need static symbol sets): `config/universe_tiers.yaml`
- Test: `tests/test_bridge_market_contract.py`, `tests/test_bridge_account_readonly.py`

**Interfaces:**
- Response contracts = master `BinanceService` / `BinanceMetadataRegistry` route outputs (`git show origin/master:src/server/routes/api.ts`, services). Keep currently-returned fields where they do not collide (additive), e.g. klines carry both `time` and `timestamp`.
- Backing: `_fapi_get` public fapi; `UniverseService`; `application/venue_filters.parse_market_filters`; static official leverage table (master `BINANCE_OFFICIAL_MAX_LEVERAGE`); account via `application/futures_preflight.FuturesReadOnlyAccountClient` (`fetch_account`, `fetch_position_mode`, `fetch_position_risk`) + `binance_funding_income.resolve_binance_credentials` (mainnet, read-only).

- [ ] Write tests with monkeypatched HTTP (no network): each route returns master field names; account without credentials → `authenticated:false, reason`; account/test-connection 401 without key; no non-GET Binance call is ever made (assert the client methods used).
- [ ] Implement; focused tests; ruff.
- [ ] Commit `feat(api): serve master market-data contracts and read-only account on the bridge`.

### Task W1-C: frontend port (A1–A11, D4, D1-UI)

**Files:** `frontend/src/**` (App, components, context, types, utils, index.css), `frontend/index.html`; create `frontend/src/components/TradingViewChartWidget.tsx`.

**Interfaces:** master `src/` at `origin/master` is the base for every file; re-apply only the Global Constraints' local adaptations. Consumes the master endpoint contracts implemented in W1-A/W1-B.

- [ ] For each differing file, start from `git show origin/master:src/<file>` and re-apply: `apiFetch`; DataLayers view/tab; SMTP port clamp; MACD/RSI computed via `utils/math` (standard convention) inside master's indicator UI; TradingView symbol mapping fix (`BTC/USDT` → `BINANCE:BTCUSDT.P`); render null `grossEdgeBps` as "--" (drop the `24.5` fallback).
- [ ] UniverseScannerView = master version on `GET /api/decision/pipeline/analyze-all`; keep local page-input clamp behaviour.
- [ ] D4: remove `DEFAULT_SNAPSHOTS`, `generateInitialKlines`, the random price-drift interval; snapshots start empty and components render a loading/"--" state until real data arrives.
- [ ] D1 UI: rebuild `ControlledSimulationView` as the 4-step flow in master `docs/plans/2026-10-19-controlled-simulation-redesign.md` (verify intent → D7 → run sandbox with D8 lights → fill/slippage/WAL ledger) on `POST /api/simulation/run`, `GET /api/simulation/p2/ledger-state`, `GET /api/simulation/p2/wal-records`, existing D7/D8 routes.
- [ ] `npm run build` passes; commit `feat(frontend): port master UI (dual-engine chart, consensus-aligned intents, scanner, settings) and drop fake market data`.

## Wave 2 (after Wave 1 is merged)

### Task W2: remaining read-only backends (B5–B8)

**Files:** create `src/sigforge/api/bridge_governance.py` (B6), `bridge_lifecycle.py` (B7), `bridge_research.py` (B8), `bridge_notifications.py` (B5); remove the corresponding placeholders/501s from `frontend_bridge.py`; tests per router.

**Interfaces:** master contracts for `/governance/status` lists, `/lifecycle/p3/{decay,drift,knowledge-base,recommendations}`, `/research/{datasets,runs,evidence,certification}`, `/research/p1/{pre-registered,evidence-chain/{id}}`, `/notifications/{config,test,dispatch}`. Backing: D7 store + attempt ledger; `AlphaDecayMonitor`, `evaluate_model_health`, `alpha/knowledge_graph`, `alpha/research_directive`; `ResearchRunStore`, `ResearchEvidenceStore`, `dataset_manifest`, `research_certification`; `HypothesisRegistry.restore_from_ledger`; `NotificationDispatcher` (Feishu) with config persisted under the data dir (secrets masked; e-mail reported as unsupported, never fake success). Lifecycle writes (`decay-record`, `recommendations/approve`) stay 501.

- [ ] Tests per router (empty stores → empty lists with `source`; populated tmp stores → master fields; notifications test returns the real dispatcher result; writes need key).
- [ ] Implement; focused tests; ruff; commit `feat(api): back governance, lifecycle, research and notification bridge reads with real stores`.

## Integration (main session, after each wave)

- [ ] Cherry-pick wave commits; resolve conflicts in `frontend_bridge.py` / `mount_frontend`.
- [ ] Regenerate characterization goldens; review that the diff is exactly the intended contract changes; commit with the wave.
- [ ] Full verification: `pytest -n 6 --dist load --timeout=900 …` (0 new failures), `ruff`, governance check, Frozen Zone zero-diff, `npm run build`.
- [ ] Real-server smoke: `python -m sigforge.cli.main serve --port 8768 --no-watch`, hit every new route, open `/ui/react/`.
- [ ] Update `docs/refactor/REFACTOR-2026-10.md` (section 9) and fold this plan into it; `CLAUDE.md` bridge notes.
