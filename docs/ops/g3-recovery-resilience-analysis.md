# G3-R Recovery Resilience — Analysis & Design (2026-08-08)

## 1. Current flow (pre-change audit)

```
Windows reboot
  -> SCM (AUTO_START, ~17s after boot)
  -> NSSM (AppExit: 0/2/3=Exit, 1/Default=Restart, AppRestartDelay 5s)
  -> serve-trading (`python -m sigforge.cli.main serve-trading --env demo ...`)
     -> write_startup_heartbeat (watchdog-visible before recovery)
     -> run_trading_startup_recovery
        -> run_ledger_recovery (UNKNOWN/SUBMITTING, venue-evidence first)
        -> ExecutionTruthStartup.run
           -> FillRecovery.recover_open_orders (recoverable orders only)
           -> build_sync_universe(local_open, recoverable, configured)
           -> for symbol in universe:
                venue_size = exchange.fetch_position_size(symbol)   # FIRST signed request
              on exception -> position_sync.mark_failed(...) -> break
           -> reconcile_execution(positions/orders/fills)
           -> is_truth_verified(...) -> persist execution_truth_state
     -> phase = ready | blocked
  -> uvicorn serves /health (phase, truth_verified, recovery_error)
```

## 2. Failure path (G3 RCA, 2026-08-08)

```
boot 10:06:47 -> service 10:07:01 (17s) -> startup recovery signed request
  while Meta Tunnel (mihomo) not ready (mihomo 10:14:05, interface 10:14:10)
  -> egress via direct WLAN (non-whitelisted IP)
  -> Binance -2015 "Invalid API-key, IP, or permissions"
  -> mark_failed -> recovery_state=failed -> opens_blocked=true
  -> NO retry, NO self-healing -> permanent BLOCKED (manual restart only)
  -> 10:14:10 tunnel connected; same credentials succeed at 10:16:55.
```

Fail-closed behavior was correct (never opened trading); the gap was recovery
resilience: a ~7-minute transient window became a permanent block because
`ExecutionTruthStartup` had no retry and nothing re-ran it.

## 3. Retry insertion points (audited)

| Point | Decision |
|---|---|
| `ExecutionTruthStartup.run` (per-venue-fetch) | Keep pure (no retry): admin `native-recovery` and tests rely on single-shot semantics. |
| `run_trading_startup_recovery` (startup orchestrator) | **Retry here** (G3-R): wraps `ExecutionTruthStartup.run` with bounded per-class retry + audit. Same reconciliation path; fail-closed final state unchanged. |
| `run_periodic_ledger_reconciliation` | Ledger-only (UNKNOWN/SUBMITTING); does NOT re-run truth. Left unchanged. |
| New `run_periodic_truth_healing` | **Self-healing here**: re-runs `run_trading_startup_recovery` (same path incl. its bounded retry) when persisted truth is unverified, throttled 5 min / 3 per hour, audited. |
| `api/app.py` lifespan | Schedule `run_periodic_truth_healing` for trading profiles with recovery wired. |

## 4. Retry policy (G3-R)

- Classification: `TRANSIENT_NETWORK` / `AUTH_OR_PERMISSION` / `UNKNOWN`
  (`recovery_resilience.classify_recovery_error`; -2015 is not distinguishable
  as auth vs IP vs permission from the response, so it maps to
  AUTH_OR_PERMISSION with a limited confirmation budget).
- Network/UNKNOWN: 1 initial attempt + 6 retries,
  delays 5 / 15 / 30 / 60 / 120 / 180 s (total ~410s, covering the boot race).
- AUTH: 1 initial + 2 confirmation retries (5 / 15 s) — never infinite.
- Every attempt audited (`recovery_retry`); first and last error preserved;
  final failure -> `phase=blocked`, `truth_verified=false`,
  `opens_blocked=true` (unchanged fail-closed contract).

## 5. Self-healing policy (G3-R)

- Trigger: persisted truth unverified (`truth_verified != true`) on a trading
  profile with `recovery_v0` wired.
- Action: re-run `run_trading_startup_recovery` (same path, incl. its bounded
  retry) — never a bypass; success flips truth via the normal reconciliation.
- Throttle: at least 300s between attempts, at most 3 per rolling hour; beyond
  that stays BLOCKED awaiting operator action.
- Audited (`recovery_heal`); failures keep `opens_blocked=true`.

## 6. Risk analysis

| Risk | Mitigation |
|---|---|
| Infinite retry loop | Hard attempt caps per class + hourly self-heal cap. |
| Retry masks a permanent auth failure | AUTH class gets only 2 confirmation retries; final failure still blocks. |
| Self-heal races a manual restart | Same reconciliation path, persisted truth is the single source; restart simply re-runs the same path. |
| Audit noise | One audit event per retry/heal attempt, bounded counts. |
| Startup delay (~7 min max) | Heartbeat is written before recovery; NSSM sees a live process; /health not served until uvicorn starts (unchanged). |
| Trading opened during failure | Impossible: opens require `truth_verified=true`; retries only re-run reconciliation. |

## 7. Files

- `src/sigforge/application/recovery_resilience.py` (new): classification + policy.
- `src/sigforge/application/trading_runtime.py`: bounded retry in
  `run_trading_startup_recovery`; `run_periodic_truth_healing` /
  `should_run_truth_healing`.
- `src/sigforge/layer5_execution/truth/startup.py`: `error_exc` propagation on
  `TruthStartupResult` (plumbing only; verification rules unchanged).
- `src/sigforge/audit/logger.py`: `log_recovery_retry` / `log_recovery_heal`.
- `src/sigforge/api/app.py`: schedule truth-healing task in lifespan.
- `tests/test_truth_recovery_resilience.py` (new): 13 tests.
