# SigForge Mainline → Small-Capital Live Readiness — Audit & Roadmap (2026-08-08)

> Status: AUDIT COMPLETE; P0 implementation in progress.
> Method: evidence-first. Every claim below was re-verified on 2026-08-08
> against the current repository (master `1cfc8ce` + working tree), the running
> Windows environment, and fresh test/preflight runs. Shadow Campaign
> #001–#017 and the divergent worktree branches (`codex/small-live-experiment`,
> `codex/e0-p1-hardening`, …) are **not** the mainline and are not followed here.

## 1. Current state (verified evidence)

| Area | Evidence |
|---|---|
| Mainline | `master` @ `1cfc8ce` (alpha + WP-08 + P1 hardening committed), plus uncommitted Production Hardening working tree (75 untracked / 37 modified). |
| Production hardening | 106 targeted tests PASS (single-instance, ledger reconcile loop + age gate, /health env, exit-code contract, soak agents, small_live config, live preflight, data isolation, truth recovery resilience, fill correction, G6 cleanup, ledger visibility). |
| Live preflight | `admin live-preflight --config-dir config/small_live --data-dir data/small_live` → VERDICT PASS, exit 0 (23 gates incl. L2 layer health). |
| Runtime | `SigForgeService` RUNNING under NSSM (`C:\Tools\nssm-2.24\win64\nssm.exe`, LocalSystem, AUTO_START): `serve-trading --env demo --config-dir config/soak_testnet --data-dir data/soak_testnet_v2 --port 8000`. Startup recovery `phase=ready`, execution truth verified. This is the WP-08F F-5 14-day demo soak (Day 0 = 2026-08-08 17:02). |
| Watchdog | Task Scheduler: `SigForge-Runtime-Watchdog` (every-minute, v2 heartbeat) + `SigForge-NativeSoak-DailyWatchdog` registered. |
| SQLite | WAL + `busy_timeout=5000` present in `persistence/repository.py` and `layer5_execution/submission/ledger.py` (NF-WP08-3 closed). |
| Recovery resilience | G3-R implemented (bounded retry + self-healing, 13 tests) — `application/recovery_resilience.py`, `trading_runtime.py`. |

## 2. Real gaps & live blockers (this audit)

### P0 — code (implemented in this milestone)

| ID | Gap | Evidence | Fix |
|---|---|---|---|
| P0-C1 | `config/small_live/sigforge.yaml` enables `santiment`, `derivatives_extra`, `observability.analysis_trace` — the approved small-capital-live design (§4/§5 of `docs/superpowers/specs/2026-08-05-small-capital-live-experiment-design.md`) mandates them **disabled** because `register_market_data_sources` / analysis traces resolve cache paths CWD-relative (`data/santiment`, `etf_flow/`, `liquidation_rollup.db`, `data/traces`) when `data_dir` is not threaded. | Config values vs design table; `layer1_data/sources/registry.py::register_market_data_sources` (no `data_dir`); `factory.py::analyze` uses `Path(at.data_root)` = `data` (CWD). | Config deltas + regression tests (this plan). |
| P0-C2 | `trade` / `trade-confirm` lack `--config-dir` / `--data-dir` — the only business-code change sanctioned by the approved plan (Task 1) never landed on `master`. | `src/sigforge/cli/trade.py` has no such args; no `tests/test_cli_small_live_dirs.py`. | Implement pass-through + tests. |
| P0-C3 | `live_preflight` isolation gate only validates the `data_dir` itself; it does not catch provider path leakage, and `data_isolation.CANONICAL_REL_PATTERNS` omits `data/santiment`, `data/traces`, `etf_flow/`, `liquidation_rollup.db`. | `live_preflight.py` `data_dir_isolated` check; `data_isolation.py` pattern list. | Add isolation-config gate + extend canonical patterns + tests. |

### P0 — environment (user-gated, NOT to be executed without approval)

| ID | Blocker | Required action | Approval gate |
|---|---|---|---|
| P0-E1 | Binance classic testnet credentials invalid (`-2015`) | **CLOSED 2026-08-08** (S1–S6 + restart window verified): classic testnet retired/fail-closed; Demo Trading is the sole test environment; `config/soak_demo` in use; testnet credentials no longer required for live promotion. | Closed by migration + rollout verification. |
| P0-E2 | Reboot / S3 sleep-wake drill not executed | Admin session: NSSM reboot drill + sleep-wake drill with crash-verify evidence. | Irreversible/disruptive ops — STOP for user. |
| P0-E3 | First real trade (≤200 USDT, HITL) | Execute `small_live` pre-live checklist §6: preflight --probe → dry-run → native-recovery → HITL first order. | Real money — STOP for user. |

### P1 (post-P0; each needs a small design decision)

| ID | Item | Status | Decision needed |
|---|---|---|---|
| P1-1 | Feishu AES body encryption (`{"encrypt": ...}`) | SHOULD, production-config dependent (`feishu_callback.py` has no decrypt path) | Adopt AES only if production uses Encrypt Key. |
| P1-2 | Automatic daily-loss/drawdown HALT loop (`RiskStateService`) | Design-deferred ("P1, later"); currently manual -10 USDT/day operator stop | Wire as automatic before live, or keep manual (user decision). |
| P1-3 | `_fill_seq` in-memory fill-id reuse window | Design-deferred (fill-id review unchanged); crash verify provides observability | Keep deferred or persist sequence (user decision). |

### P2 (hardening / hygiene)

| ID | Item |
|---|---|
| P2-1 | Notification consolidation (N3 vs N1 Feishu clients) |
| P2-2 | Workflow dual-track cleanup (YAML DAG vs analyze/trade) |
| P2-3 | Doc drift: README mojibake, `runtime-status.md`, small_live YAML header comment, soak status docs |
| P2-4 | Known baseline flakes (ccxt registry network; phase13 heartbeat data-dependent) — kept untouched per discipline |

## 3. Roadmap sequence

```text
P0-C1 + P0-C2 + P0-C3 (this milestone, TDD, branch codex/p0-small-live-isolation)
  -> targeted + WP-08 + security + env/execution regression, ruff clean
  -> logical commits: (1) production hardening as-is, (2) phase13 in-flight
     windowless-subprocess work, (3) P0 closure
  -> P0-E1 closed (classic testnet retired) -> reboot/S3 drill (P0-E2)
     -> small_live pre-live checklist -> first live trade (P0-E3)
P1-1/P1-2/P1-3 (after P0, with user decisions)
P2-1..P2-4 (continuously, low risk)
```

## 4. Non-goals (unchanged)

- No change to Frozen Zone semantics (OMS / Risk / Safety / Truth / Fill chain).
- No automatic TradeIntent / strategy loop in `serve-trading` (explicit /trade only).
- No promotion of Alpha Validity / Profitability claims from the live experiment.
- No modification of canonical / phase13 / claim data.
