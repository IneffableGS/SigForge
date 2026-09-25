# SIGFORGE Engineering Completion Matrix

> **Type:** Engineering completion baseline (read-only audit + planning artifact)
> **Date:** 2026-08-09
> **HEAD:** `76f9051467e779902733b3c14fa291c5a9dd81d5` (master == origin/master; worktree clean except untracked plan doc)
> **Method:** Requirement → Implementation → Test → Config → Caller → Runtime → Production Path, verified against code + tests + configs + git + ADRs/plans. No writes, no test execution, no trade endpoints.
> **Scope:** Whole repo, with P0-E3 treated as a frozen baseline (see §C).

Status vocabulary: `COMPLETE` / `PARTIAL` / `MISSING` / `PLANNED` / `DEFERRED` / `TECH-DEBT` / `DEAD` / `DEPRECATED`.

Legend: I=Implemented, T=Tested, C=Configured, W=Wired into runtime, P=Production path closed (evidence).

---

## A. Completion Matrix

| Domain | Capability | I | T | C | W | P | Status | Priority | Blocker |
| ------ | ---------- | - | - | - | - | - | ------ | -------- | ------- |
| L0 | Config center / settings / profile router | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L0 | Dependency assembly (factory) | Y | Y | Y | Y | Y | COMPLETE (TECH-DEBT: manual wiring, no container; large `factory.py`) | P2 | – |
| L0 | Runtime lifecycle (serve / serve-trading / mode runtime / single-instance) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L0 | Service mgmt (NSSM, scheduled tasks, watchdog, drills) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L0 | Observability (health, metrics, heartbeat, analysis trace) | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L0 | Environment separation (demo/mainnet, testnet fail-closed, credential isolation) | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L1 | OHLCV / ticker | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L1 | Funding / open interest | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L1 | Liquidation (Binance WS rollup + Coinalyze/Xoomar fallbacks) | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L1 | Orderbook snapshot (REST depth) | Y | Y | Y | Y | Y | COMPLETE (data only) | P1 | – |
| L1 | Realtime orderbook stream (`depth@`/`diffDepth`) | N | N | N | N | N | MISSING | P1 | Blocker for OFI/CVD v2 |
| L1 | OFI / CVD slope / cancel pressure | N | N | N | N | N | MISSING (single-window CVD from aggTrades exists, no factor/timeseries) | P1 | realtime feed |
| L1 | On-chain / flow (netflow, whale, stablecoin) | Y | Y | P | P | P | PARTIAL (CryptoQuant/Santiment keyed; free fallback = BTC dominance + DefiLlama stablecoins + ETF; whale tracking minimal) | P2 | API keys for full stack |
| L1 | Market regime (soft v2) | Y | Y | Y | P | P | PARTIAL (implemented + wired in default profile; OFF in small_live; no HMM/transitions/liquidity regime) | P1 | first-live observations before enablement |
| L1 | External data (macro/news/DeFi/ETF/social) | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L2 | Factor engine + sets (technical/derivatives/onchain/news/graph) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L2 | Orderbook factor set (5 static factors) | Y | Y | N | N | N | PARTIAL (implemented + tested; no profile enables `"orderbook"`; no factor-panel production path) | P1 | research profile + evidence |
| L2 | Factor validation (IC, acceptance, panel, decay, leaderboard) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L2 | Forecast models + fallbacks (heuristic/structural/ml-direction/kronos + optional) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L2 | Training (multi-horizon, purged CV, calibration, tuning), walk-forward | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L2 | Prediction v2 contract (`expected_return`, `expected_drawdown`, `regime_probability`) | Y | Y | N | N | N | PARTIAL (fields + adapter + tests exist; R/R gate never receives fields in production) | P1 | wiring (Sprint 1) |
| L3 | Research engine / plugins / trust gate | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L3 | News intelligence + Gemini grounding | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L4 | Council, debate, supervisor, PM, JSON seats, dual brain | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L4 | Formal consensus / arbitration / dissent metrics | P | P | N | N | N | PARTIAL (votes + risk-note dissent recorded; no formal protocol) | P3 | – |
| L5 | Native OMS + order lifecycle | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | HITL approval + expiry + `auto_confirm_modes=[]` | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | ExecutionQuote + stale gate | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Submission ledger + idempotency | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Fill immutability | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Kill switch / emergency flatten / safety state machine | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Risk rules / risk state / risk halting / protector stops / thin capital | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Execution truth / reconciliation / recovery / position sync | Y | Y | Y | Y | Y | COMPLETE (FROZEN) | P0 | – |
| L5 | Portfolio hard sizing (single-asset) | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L5 | Multi-asset portfolio optimizer | Y | Y | N | P | N | PARTIAL (advisory-only correlation weighting per ADR-0304; no HRP/constraints; not written to Prediction.extensions) | P2 | – |
| L6 | Memory (chroma/in-memory/embeddings/layers/RAG) | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| L6 | Lazy memory construction for ops CLIs | N | N | N | N | N | MISSING / TECH-DEBT (app build eagerly creates canonical chroma) | P2 | Sprint 1 |
| L7 | Alpha lifecycle / gates / scorecard / decay / pruning / claim gate | Y | Y | Y | Y | Y | COMPLETE | P1 | – |
| L7 | Strategy Bandit (DiscountedLinUCB, recorder, reward, scorecard) | Y | Y | P | P | N | PARTIAL (runtime observation-only and OFF; learned policy never feeds production selection) | P1 | first-live samples + reward stability |
| L7 | Bandit persistence | P | P | N | N | N | PARTIAL (ledger replay + CLI only; no production checkpoint) | P1 | – |
| L7 | Online learning (river/FTRL/SGD) | N | N | N | N | N | DEFERRED (ADR-0303) | P2 | scorecard/bandit stability |
| L7 | Drift detection | N | N | N | N | N | MISSING (only stale `.pyc` from unmerged worktree) | P2 | – |
| L7 | Model versioning / rollback | P | P | N | N | N | MISSING (only `feature_schema_version`) | P2 | – |
| L7 | Batch optimizer / adaptation tick / retrain / offline sizing | Y | Y | Y | P | P | COMPLETE (CLI-gated apply) | P2 | – |
| L7 | FinRL | P | P | Y(dead) | N | N | PARTIAL (extra `[finrl]`; `evolution.finrl.enabled` has no consumer) | P3 | – |
| Ops | FillIngest isolation | Y | Y | N | N | N | TECH-DEBT (no `--config-dir/--data-dir`; default `config/`+`data/`; `--paper` flag dead) | P2 | Sprint 1 |
| Ops | Canonical Chroma hygiene | N | N | N | N | N | TECH-DEBT (`data/sigforge_chroma/chroma.sqlite3` touched by default-path app builds) | P2 | Sprint 1 |
| Ops | SignalBridge path unification | Y | Y | N | N | N | TECH-DEBT (duplicate nested bridge DBs inside `data/small_live`) | P2 | Sprint 1 |
| Ops | Backup automation | P | N | N | N | N | PARTIAL (manual `data/archive` only) | P2 | – |
| Ops | `_fill_seq` persistence | P | P | N | N | N | PARTIAL / DEFERRED (documented collision window) | P2 | independent WP |
| Ops | News PIT data | N | N | N | N | N | DEFERRED (ADR-0514; blocks `event_risk` claims) | P2 | – |
| Ops | Feishu AES decryption | N | N | N | N | N | DEFERRED | P3 | – |
| Ops | Notification consolidation (N3) | N | N | N | N | N | DEFERRED | P3 | – |
| Research | Backtest / walk-forward / purged CV / OOS / disclosure | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| Research | Monte Carlo / stress testing | N | N | N | N | N | MISSING | P2 | – |
| Research | Experiment tracking / parameter optimization | Y | Y | Y | Y | Y | COMPLETE | P2 | – |
| Research | Orderbook research profile | N | N | N | N | N | MISSING (prerequisite to enable factor set) | P1 | Sprint 2 |
| P3 | Thompson Sampling | N | N | N | N | N | MISSING | P3 | – |
| P3 | UCB1 (non-contextual) | N | N | N | N | N | MISSING (LinUCB only) | P3 | – |
| P3 | Whale-wallet intelligence | N | N | N | N | N | MISSING | P3 | – |
| P3 | Stablecoin-supply feature | P | P | P | P | P | PARTIAL (DefiLlama data present; not a first-class factor) | P3 | – |
| P3 | Formal council arbitration | P | P | N | N | N | PARTIAL | P3 | – |

---

## B. Open Work Inventory

### P0 — Safety / money / production correctness

No open P0 work in master; the frozen baseline is complete. P0-adjacent watch items (do NOT change semantics; monitor only):

1. `_fill_seq` in-memory collision window (`docs/superpowers/specs/2026-08-07-sigforge-wp08-readiness-audit.md` R5/NF-P1-2) — documented PARTIAL/DEFERRED, non-blocking.
2. `alpha.ops_gate.force_open: true` in `config/sigforge.yaml` and `config/soak_demo/sigforge.yaml` — demo/soak override that bypasses ops-gate soft-block. `live_preflight` fails closed when `force_open` is not False, so small_live (false) is safe; still revert the canonical default before any non-demo use.

### P1 — Core Alpha / Prediction / Strategy

| # | Item | Evidence | Disposition |
| - | ---- | -------- | ----------- |
| 1 | Orderbook Alpha: static factors implemented, not enabled | [orderbook.py](D:/SigForge/src/sigforge/layer2_factor/orderbook.py:1), `FACTOR_SETS["orderbook"]` ([registry.py](D:/SigForge/src/sigforge/layer2_factor/registry.py:44)); no config/profile enables it | Research profile → IC/OOS → governance (Sprint 2) |
| 2 | Orderbook realtime feed + OFI/CVD/slope | No `depth@` anywhere; aggTrades single-window CVD only | New data-layer work (Sprint 2 phase 2) |
| 3 | Prediction v2 R/R gate not wired | [decision_pipeline.py](D:/SigForge/src/sigforge/application/decision_pipeline.py:468) calls `gate.allow(...)` without `expected_return/expected_drawdown`; [gate.py](D:/SigForge/src/sigforge/layer7_evolution/alpha/gate.py:48) requires them | Wire + keep `rr_gate_enabled=False` (Sprint 1) |
| 4 | Strategy Bandit not in production selection | [decision_pipeline.py](D:/SigForge/src/sigforge/application/decision_pipeline.py:560) uses `BanditPriorAdapter().from_alpha_scores()` — alpha scores, not bandit state | Observe/replay only until reward+context stable |
| 5 | Bandit dead config | `bandit_enabled`, `bandit_alpha`, `bandit_gamma`, `bandit_lambda_*`, `bandit_horizon_bars` in [settings.py](D:/SigForge/src/sigforge/core/config/settings.py:335) have no consumers (only `bandit_scorecard_decay` is read at [factory.py](D:/SigForge/src/sigforge/application/factory.py:262)) | Remove or deprecate (Sprint 1) |
| 6 | Regime v2 convergence + live enablement | [regime_engine_v2.py](D:/SigForge/src/sigforge/layer2_forecast/regime_engine_v2.py:38) implemented; small_live/soak_demo do not set `regime_v2_enabled` (default False); no HMM/transitions/liquidity regime | Research first; enable in live only after observations (Sprint 3) |
| 7 | Realtime orderbook → microstructure Alpha chain | Dependency: feed → timeseries → OFI/CVD → prediction | Foundational work (Sprint 2) |

### P2 — Engineering / data / ops

| # | Item | Evidence | Disposition |
| - | ---- | -------- | ----------- |
| 1 | FillIngest isolation | [admin.py](D:/SigForge/src/sigforge/cli/admin.py:101) `fill-ingest` has only `--paper`/`--json`; [cmd_fill_ingest](D:/SigForge/src/sigforge/cli/admin.py:925) → `build_app(mode)` with default `config/`+`data/` | Sprint 1 (add dirs flags, light app, lazy memory) |
| 2 | Canonical Chroma writes | [factory.py](D:/SigForge/src/sigforge/application/factory.py:1009) constructs `ChromaMemoryStore(data/sigforge_chroma)` eagerly on app build; file mtime confirms recent touch | Sprint 1 (lazy/opt-out memory) |
| 3 | SignalBridge path duplication | `_resolve_signal_bridge_path` ([factory.py](D:/SigForge/src/sigforge/application/factory.py:176)) can produce `data/<profile>/data/sigforge_signals.db`; both that and `data/<profile>/sigforge_signals.db` exist under `data/small_live` | Sprint 1 (unify + isolation test) |
| 4 | Dead config cleanup | `bandit_*` keys (above), `evolution.finrl.enabled` ([settings.py](D:/SigForge/src/sigforge/core/config/settings.py:462)) with no consumer | Sprint 1 (classify per item) |
| 5 | Dead code | `maybe_stash_bandit()` ([decision_pipeline.py](D:/SigForge/src/sigforge/application/decision_pipeline.py:173)) zero callers | Remove or document (Sprint 1) |
| 6 | Monte Carlo / stress testing | zero matches in `src` | New research tooling (Sprint 2/3) |
| 7 | Drift detection | module absent in master (stale `.pyc` only) | New (Sprint 3, before online learning) |
| 8 | Model versioning / rollback | only `feature_schema_version` in artifact | New (Sprint 3) |
| 9 | Backup policy | manual `data/archive` only | New (Sprint 2) |
| 10 | `_fill_seq` persistence | PARTIAL/DEFERRED | Independent WP |
| 11 | News PIT | DEFERRED (ADR-0514) | After claim-gate needs |
| 12 | `force_open: true` in default/soak configs | [sigforge.yaml](D:/SigForge/config/sigforge.yaml:270), soak_demo | Revert to false + preflight test |

### P3 — Enhancement / research

Thompson Sampling, UCB1, whale-wallet intelligence, stablecoin-supply feature, formal council arbitration, FinRL wiring, notification consolidation (N3), Feishu AES.

---

## C. Frozen Zone Report

The following are FROZEN (no modification without an approved, reproducible P0 blocker report):

**Files / modules (exact):**

- `src/sigforge/layer5_execution/oms.py` (native OMS, order lifecycle)
- `src/sigforge/layer5_execution/approval.py`, `approval_policy.py` (HITL approval semantics)
- `src/sigforge/layer5_execution/submission/ledger.py` (submission ledger)
- `src/sigforge/layer5_execution/safety/` (kill, flatten, machine, state, store, gate)
- `src/sigforge/layer5_execution/risk/`, `risk_state/` (risk rules, halting, protectors, capital guard)
- `src/sigforge/layer5_execution/truth/` (startup, reconciliation, sync, verified)
- `src/sigforge/layer5_execution/recovery/` (fill recovery, ledger recovery, position sync, fill correction)
- `src/sigforge/layer5_execution/exchange/binance.py`, `execution_quotes.py` (venue adapter + ExecutionQuote)
- `src/sigforge/core/config/binance_env.py`, `core/secrets/provider.py` (credential isolation, demo/mainnet)
- `src/sigforge/application/live_preflight.py` (live gate)
- `config/small_live/` and `config/soak_demo/` (live/soak profiles, limits, flags)

**Semantics (regardless of file):**

- live order lifecycle semantics; live credential resolution; capital limits; approval semantics; safety gates; position truth; fill accounting; recovery semantics; kill/flatten semantics; `auto_confirm_modes=[]`; `force_open=false` (small_live); `soft_block_modes=[live]`; small-capital limits; approval expiry; `trade --live` / `trade-confirm --live`.

**Verification this audit:**

- HEAD = `76f9051467e779902733b3c14fa291c5a9dd81d5`; master == origin/master.
- Worktree: only untracked `docs/superpowers/plans/2026-08-08-small-capital-live-safety-closure.md` (audit trail, not part of baseline).
- This audit made zero modifications; Frozen Zone integrity is intact.
- Any future feature branch must show `git diff 76f9051` and explicitly declare Frozen Zone contact.

---

## D. Recommended Development Plan (dependency-ordered)

```text
Phase 0 (blockers/preconditions): none P0. P1 enabler = realtime orderbook feed.

Sprint 1 — Engineering hygiene + production wiring (Zone B, no Frozen contact)
  1. FillIngest isolation (dirs flags, light app, lazy memory)
  2. SignalBridge path unification + isolation tests
  3. Prediction v2 R/R wiring (flag stays OFF)
  4. Dead config/code disposition (bandit_*, finrl, maybe_stash_bandit)
  Depends on: nothing. Unblocks: trustworthy data boundaries, R/R evidence.

Sprint 2 — Orderbook Alpha research (independent worktree)
  Phase 1: research profile enables "orderbook" → normalization → panel → IC → decay → OOS → governance
  Phase 2: Binance depth WS → diffDepth → timeseries → OFI/CVD slope → cancel pressure → microstructure features
  Depends on: Sprint 1 (clean data), realtime feed for phase 2.
  Promotion: research → backtest → OOS → governance → shadow. NOT live.

Sprint 3 — Regime / Prediction / Bandit research
  Regime: source-of-truth convergence → transition probabilities → persistence → liquidity regime
          (HMM only if it beats RegimeEngineV2 on data)
  Bandit: reward definition freeze → context schema freeze → regret evaluation →
          selection-vs-alpha-score baseline → persistence reliability
  Prediction: R/R shadow evidence → optional enablement proposal
  Depends on: first-live fills (observation data) + Sprint 1.

Sprint 4 — Post-observation productionization (Zone C, gated)
  Only after evidence: bandit production selection proposal, regime-v2 live enablement,
  PnL/execution truth reconciliation review, online learning re-evaluation (per ADR-0303).
```

**Promotion ladder for every Alpha feature (mandatory):**

```text
Research → Unit Tests → Integration Tests → Backtest → OOS → Governance/Claim Gate
→ Paper/Shadow → Observation → Production Proposal → Human Approval
```

No `Code → small_live → live` shortcuts.
