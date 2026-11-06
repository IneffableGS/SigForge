# SIGFORGE Sprint 1 Plan — Engineering Hygiene + Production Wiring

> **Status:** PROPOSED (audit phase; awaiting approval — do not implement until approved)
> **HEAD baseline:** `76f9051467e779902733b3c14fa291c5a9dd81d5`
> **Zone:** B (Safe to develop now). Zone A (Frozen) contact: **none**. If any planned edit touches a Frozen file/semantic, STOP and report.
> **Worktree:** one branch per concern (`develop/p2-ops-isolation`, `develop/p1-prediction-v2-wiring`) or a single `develop/sprint1-hygiene`; never master.

---

## 1. FillIngest isolation

### Why
`sig-forge admin fill-ingest` builds the full app with default `config/` + `data/`, which constructs the Chroma store and mounts canonical databases. The command belongs to the soak/FT ops family; it must target an explicit profile data dir and must not create Chroma state it never uses.

### Modify

- `src/sigforge/cli/admin.py`
  - `fill-ingest` subcommand: add `--config-dir` (default `config/soak_demo`) and `--data-dir` (default `data/soak_testnet_v2`), matching sibling ops commands (`ledger-reconcile`, `fill-correction`, `online-adaptation-tick`).
  - `cmd_fill_ingest`: pass the resolved dirs through instead of `build_app(mode)` defaults.
  - Remove/repurpose the dead `--paper` flag (it is not consumed by `mode_from_args`).
- `src/sigforge/application/factory.py`
  - `build_fill_ingest_service`: accept an explicit `config_dir`/`data_dir` (or build from a lighter assembly) and a `with_memory: bool = False` contract.
  - `_build_memory_store`: add an opt-out (`build_memory=False` or lazy construction) threaded through the app builders **as an additive optional kwarg** — default behavior byte-identical for all existing callers.
- `src/sigforge/api/app.py` serve fill-ingest loop: reuse the same explicit-dir resolution (serve already has `--config-dir/--data-dir`; pass them into the loop).

### Do NOT modify

- `layer5_execution/**` (OMS, safety, risk, truth, recovery, approval)
- `config/small_live`, `config/soak_demo`
- credential resolution, binance_env, secrets provider
- `live_preflight.py`

### Tests (each must state the production behavior it proves)

1. `test_fill_ingest_cli_dirs`: `cmd_fill_ingest` with `--config-dir X --data-dir Y` builds bridge + evaluation ledger under `Y`, not `data/`. Proves ops commands respect profile isolation.
2. `test_fill_ingest_canonical_unchanged`: running fill-ingest against a temp data dir leaves `data/sigforge_chroma/chroma.sqlite3` mtime/size unchanged (and no new canonical DB rows). Proves canonical state is untouched.
3. `test_fill_ingest_no_chroma`: app/service built with `with_memory=False` never creates a chroma directory. Proves no unnecessary component construction.
4. `test_signal_bridge_single_path`: for a profile data dir, exactly one bridge DB path is resolved and used by fill-ingest. Proves path resolution is unified.
5. Regression: existing `test_fill_ingest*.py` and `test_data_isolation.py` stay green; default builder behavior unchanged.

## 2. Prediction v2 R/R wiring (flag stays OFF)

### Why
`AlphaGate.allow()` implements the R/R check, and `tests/test_alpha_gate_rr.py` covers it — but `run_alpha_gate()` never passes `expected_return`/`expected_drawdown`, so the gate can never fire in production even if enabled. This sprint only fixes the wiring; `rr_gate_enabled` remains `False`, so live decision semantics are unchanged.

### Modify

- `src/sigforge/application/decision_pipeline.py` — `run_alpha_gate()` (~line 424)
  - Derive `expected_return` from the forecast (`forecast_return`) and `expected_drawdown` via the same quantile derivation the adapter uses (expose the adapter helper as public rather than duplicating logic).
  - Pass both into `gate.allow(...)` at line ~468.
- `src/sigforge/contracts/adapters/forecast_to_prediction.py` — expose `_expected_drawdown` as a public `expected_drawdown_from_forecast` helper (additive; no behavior change).

### Do NOT modify

- `AlphaGate` logic, thresholds, `rr_gate_enabled` default, `config/small_live`, any L5 semantics.

### Tests

1. Unit: `expected_drawdown_from_forecast` returns p10/p90-derived values (long vs short) and None-degrades.
2. Production-path integration: `decision → run_alpha_gate → AlphaGate.allow` with `rr_gate_enabled=True` (test-only settings) proves the fields arrive — assert the gate rejects a low-R/R forecast; then assert with the real config (`rr_gate_enabled=False`) the path is byte-equivalent to today (no rejection).
3. Regression: `test_alpha_gate_rr.py`, `test_prediction_v2.py` stay green.

## 3. Dead configuration / code disposition

Decision matrix (choose per item; no deletion of design-meaningful interfaces without a written disposition):

| Item | Location | Evidence | Disposition (recommended) |
| ---- | -------- | -------- | ------------------------- |
| `forecast.bandit_enabled` | settings.py:335 | no consumer (gate is `bandit_runtime.enabled`) | DEPRECATE: keep parsing, warn if set true; remove in a later cleanup after grep audit |
| `bandit_alpha` / `bandit_gamma` | settings.py:336-337 | factory hardcodes `alpha=1.0, gamma=0.98` | WIRE (consume in `_build_bandit_recorder`) — small, honors existing design intent |
| `bandit_lambda_*` / `bandit_horizon_bars` | settings.py:338-342 | no consumer (`RewardConfig()` defaults) | WIRE or DEPRECATE; prefer wiring into `RewardConfig` so config is meaningful |
| `evolution.finrl.enabled` | settings.py:462 | no consumer (trainer is optional `[finrl]` extra) | KEEP (design intent for optional extra); add a doc note "not runtime-wired"; do not delete |
| `maybe_stash_bandit()` | decision_pipeline.py:173 | zero callers | REMOVE (superseded by `record_bandit_observation`), or keep only if a research caller is planned; if kept, add a caller + test |

### Tests

- For DEPRECATE: setting `bandit_enabled=true` produces a warning and does NOT change runtime behavior.
- For WIRE: `_build_bandit_recorder` uses `settings.forecast.bandit_alpha/gamma`.
- For REMOVE: module imports/tests no longer reference `maybe_stash_bandit`.

---

## Frozen Zone proof (Sprint 1 exit criteria)

- `git diff 76f9051 --stat` shows ONLY: `src/sigforge/cli/admin.py`, `src/sigforge/application/factory.py`, `src/sigforge/application/decision_pipeline.py`, `src/sigforge/contracts/adapters/forecast_to_prediction.py`, `src/sigforge/core/config/settings.py` (if disposition changes it), `src/sigforge/api/app.py`, `tests/**`, docs.
- Zero diffs under `layer5_execution/`, `core/config/binance_env.py`, `core/secrets/`, `application/live_preflight.py`, `config/small_live/`, `config/soak_demo/`.
- Full test suite green; new tests all state their production behavior.
- No live trade commands executed; no credentials touched; no scheduled tasks/services changed.

## Out of scope for Sprint 1

Orderbook enablement, realtime feeds, bandit production selection, regime-v2 enablement, HMM, Monte Carlo, drift detection, online learning, any Frozen Zone edit. These are Sprint 2+ and require evidence first.
