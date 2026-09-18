# PHASE 8 REPORT — Peripheral Ownership / Boundary / Legacy Classification (READ-ONLY, TYPE B)

All items classified per instruction; NO deletion, NO stop of any collector/watchdog/scheduler, NO Frozen Zone / spine / certification / threshold / Safety Gate / HITL / OMS change, NO code change.

## 1. Orchestrator / analyze conditional direct publish (full forward + reverse trace)

FACT (publishers, exhaustive source scan): exactly two sites publish `EventType.TRADE_INTENT`:
1. `application/trade_intent_publish.py:72` (`ensure_trade_intent_published`) — callers: `AnalyzeService._publish_trade_intent` (factory.py:1262) used by the analyze path (factory.py:1755) and the trade mainline (trade_service.py:588).
2. `layer4_decision/orchestrator.py:750` — fires only when `intent and publish and publish_intent and self._bus`.

FACT (forward trace of #2): the only callers passing `publish_intent` are `decision_pipeline.run_council` (called from factory.analyze with `publish_intent = self._app.intent_handler is None`, factory.py:1447) and `workflow/nodes/council.py:29` + `workflow/compare.py:226` (both `publish_intent=False`). In every factory build, `intent_handler` is created if and only if `pipeline` is created (factory.py:388-399). Therefore `publish_intent=True ⇔ pipeline is None ⇔ no execution consumer exists`.

FACT (reverse trace): the ONLY bus subscriber of `TRADE_INTENT` is `ExecutionIntentHandler.handle` (execution_handler.py:58). `DecisionLedgerProjector` maps spine events to ledger stages only (persistence, no execution).

VERDICT: **NOT A BYPASS under current wiring** — the orchestrator publish without an execution subscriber is an event-store/audit projection. Residual risk (registered, not fixed): the invariant is a wiring assumption ("no pipeline ⇔ no subscriber"), not an enforcement gate. CLASSIFICATION: **NON-BLOCKING / DOCUMENTATION**; PROPOSED CHANGE (Human Gate, not implemented): make `publish_intent` derived from an explicit capability flag instead of `intent_handler is None`.

## 2. Trade-mainline L4 publish (post-Phase 3)

FACT: trade flow passes `publish_trade_intent=False` (trade_service.py:329-331) and the factory publish site is wrapped in `if publish_trade_intent:` (factory.py:1754). Verified by `tests/test_strategy_trade_intent_wiring.py` + updated `tests/test_analyze_service.py`. CLASSIFICATION: **RESOLVED (Phase 3)**.

## 3. Non-trade analyze path L4 publish

FACT: analyze CLI/API on an app WITH execution keeps `publish_trade_intent=True`; the L4 intent can be published → `ExecutionIntentHandler` → `pipeline.propose`. FACT: `requires_approval` (approval_policy.py) always creates a PendingApproval for OPEN_LONG/OPEN_SHORT/ADD/REVERSE in EVERY mode (never auto-executed inside propose); CLOSE/FORCE_REDUCE auto-execute inside propose only when `approval_expired_v0` is ON and `auto_close_reduce` is True. Live-mode publication is fail-closed via `run_alpha_gate` (decision_pipeline.py:586-605, "live alpha gate missing (fail-closed)" / "production live requires ENHANCE_ACTIVE measured edge"). CLASSIFICATION: **NON-BLOCKING / DOCUMENTED RISK** (CLOSE/REDUCE auto-execution in non-live modes is designed risk-reduction behavior; opens are always HITL). PROPOSED CHANGE (Phase 9+/Human Gate): route ALL non-trade analyze publications through an advisory-only channel.

## 4. Scheduled Tasks (runtime inventory, Windows Task Scheduler, queried 2026-09-18)

| Task | State | Action | Classification |
|---|---|---|---|
| SigForge-Runtime-Watchdog | Ready | `scripts/ops/watchdog.py --once --heartbeat D:\SigForge\D:\SigForge\data\soak_demo\health\... --state D:\SigForge\D:\SigForge\...` | **UNKNOWN / DEFECT (args)**: the registered Arguments contain a DOUBLED path segment (`D:\SigForge\D:\SigForge\...`); that directory does not exist (`Test-Path` = False). The task cannot write its intended heartbeat/state files. No execution capability (watchdog only reads heartbeat). PROPOSED CHANGE (Human Gate — scheduler change): fix the Arguments. NOT fixed. |
| SigForge-HBboCD-Watchdog | Ready | `forward_collector_monitor_alert.ps1 -Root D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915 ...` | H-BBO-CD research collector monitor (disk budget/alert). Research/monitoring only. NON-BLOCKING. |
| SigForge-Micro13-Watchdog + 4 × Micro13-Supervisor | Ready | `scripts/research/microstructure/watchdog.py --once` | Micro13 research monitoring. NON-BLOCKING / LEGACY-CANDIDATE. |
| SigForge-NativeSoak-Daily / DailyWatchdog | Ready | `scripts/ops/run_daily.ps1` → `scripts/ops/daily_check.py` (health check only) | Soak ops health. No trading. NON-BLOCKING. |
| SigForge-NativeSoak-Drill-Day3/7/12 | Ready (no next run) | ops drills | LEGACY / NON-BLOCKING. |
| SigForge-P0-DailyAlpha | **Disabled** | (not queried further) | DISABLED / LEGACY. |
| SigForge-P0-FillIngest | Ready | `_sigforge_launch.vbs admin fill-ingest` | Truth/fill ingestion (read-side truth sync), not order placement. NON-BLOCKING. |
| SigForge-P5-DailyVerify / P5-Watchdog | Ready | `scripts/p5_continuity_supervisor.py` | P5 continuity (currently FAIL_CLOSED per governance_state — pre-existing). NON-BLOCKING / DOCUMENTED. |
| SigForge-Phase13-Accumulate (×4 duplicates) | Ready | `scripts/phase13_accumulate.py --approval-timestamp ...` | L7 accumulation; no execution path (see §7). LEGACY / DUPLICATE-ENTRIES (note: 4 identical task rows exist). |

No scheduled task invokes the trade mainline or places orders. CLASSIFICATION: **NO UNKNOWN EXECUTION OWNERSHIP FOUND**.

## 5. L5 → L7 native_projection

FACT: `pipeline.py:789-807` (flag `native_alpha_projection_v0`, default False, enabled in small_live/soak_demo profiles per approved C1-FZ gates) calls `layer7_evolution/alpha/native_projection.py::project_native_outcome_to_live_alpha`, which writes `live_alpha` entries with `alpha_bps = 0.0` (promotion/execution samples only; `PROMOTION_MODES = {testnet, live}`; idempotent on fill_id). FACT: `layer7_evolution` contains NO import of pipeline/propose/exchange (exhaustive scan). Direction is strictly production → L7 persistence. L7 has no execution path. CLASSIFICATION: **BOUNDARY CLEAR (one-way persistence projection); L7 Fate NOT adjudicated (per instruction)**.

## 6. IntentSource terminology (analysis only, enum NOT modified)

FACT: `contracts/intent_source.py` = {SIGNAL, AI, HUMAN, EXTERNAL, RESEARCH_ADVISORY, EXPERIMENTAL}. FACT: the certified Strategy TradeIntent leaves `intent_source=None` (intent_adapter default) — the Option A producer has no enum identity, while generic L4/AI intents can carry AI/SIGNAL. CLASSIFICATION: **NAMING/SEMANTICS GAP — NON-BLOCKING** (fail-closed behavior does not depend on the enum today). PROPOSED CHANGE (Human Gate H9-adjacent, NOT implemented): add `CERTIFIED_STRATEGY` (or `STRATEGY_ENGINE`) and stamp it in `strategy_decision_to_intent`.

## 7. L7 ownership

FACT: `layer7_evolution` = evidence/evaluation/evolution plane (EvaluationLedger, alpha validation, runtime resolvers). FACT: no execution imports (see §5 scan). `EvolutionService` publishes non-execution events only. CLASSIFICATION: **RESEARCH/EVALUATION PLANE — NOT an execution brain (PROVEN by source scan this phase)**.

## 8. Candidate / production strategy registry

FACT: `application/strategy_authority.py` provides `CertifiedStrategyVersion` (immutable binding, fingerprinted, `matches_candidate`, `requires_recertification`, `supersede`) but it is IN-MEMORY ONLY — no durable registry exists; callers: `hourly_research_cycle.py` (itself orphaned, see §10) and the module itself. The trade path verifies candidate↔decision provenance directly and does not require a registered version. CLASSIFICATION: **PARTIAL — persistence gap registered (Phase 1 finding #8 still open)**. PROPOSED CHANGE (Human Gate): durable Production Strategy Registry wired into the trade path.

## 9. Persistence ownership (inventory only — nothing deleted)

FACT: DB inventory includes (non-exhaustive): `data/binance_official_sample/uni_l1.db` (~35 MB), `data/experiment0/*` (10 DBs), `data/simulation_runs/*` (per-run sigforge.db + submission_ledger.db), `data/soak_demo`, `data/small_live`, `data/p5_continuity`, `data/rg05_v2_research`, `data/rg06_research`, chroma stores, feature_store. Ownership: decision ledger / event store / evaluation ledger are created per app data_dir by factory builds; research DBs under research/experiment dirs. No DB was deleted, moved, or modified this phase. CLASSIFICATION: **DOCUMENTED; legacy/test DBs remain (per instruction)**.

## 10. hourly_research_cycle

FACT: `run_hourly_cycle` (hourly_research_cycle.py:202) has NO production caller (exhaustive scan: only the definition). It performs advisory candidate evaluation with defensive `certification_reference_valid` checks and no publication/execution. CLASSIFICATION: **ORPHAN-CANDIDATE / NON-BLOCKING** (Phase 1 finding #7 confirmed).

## 11. Runtime-Watchdog heartbeat evidence

FACT: `data/soak_demo/health/sigforge_heartbeat.json` LastWriteTime = 2026-09-18 12:40:38 (fresh), while the registered Runtime-Watchdog task Arguments point at a nonexistent doubled path (§4). The actual writer of the fresh heartbeat is UNKNOWN (likely the soak demo runtime itself). CLASSIFICATION: **UNKNOWN — registered, not fixed**.

## 12. soak_demo force_open

FACT: `config/soak_demo/sigforge.yaml:249` has `force_open: true` (soak_demo is NOT a live profile; `config/governance.yaml` live_profiles = [small_live], whose `force_open: false` is enforced by `security_boundary`). CLASSIFICATION: **NON-BLOCKING / DOCUMENTED** (demo profile; live profile enforcement verified PASS).

## Tests / Governance evidence

- No code changed in this phase; governance check re-run in Phase 3/4: `verdict=PENDING exit_code=0` with unchanged pre-existing items only.
- Human Gate items raised (NOT implemented): §1 wiring flag, §3 advisory-only analyze publish, §4 watchdog task args, §6 IntentSource value, §8 durable registry, §12 — all recorded as PROPOSED CHANGE / HUMAN GATE.

## Status

**PROVEN (classification complete; no bypass found; no fixes applied per instruction).**
