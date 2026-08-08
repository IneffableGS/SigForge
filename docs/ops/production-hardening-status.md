# SigForge Production Hardening — Runtime Status (2026-08-07)

> Supersedes the NOT VERIFIED rows of `docs/ops/runtime-status.md` for the
> items listed below. Baseline: `master @ 6a6be99` + Production Hardening
> working-tree changes (single-instance lock, periodic ledger reconciliation,
> /health environment block, soak agents, service lifecycle, crash-drill
> verify, small_live profile + live preflight gate).

## Verified (code + tests + real smoke where noted)

| Item | Status | Evidence |
|---|---|---|
| Startup Recovery wired into serve-trading | VERIFIED | `cli/analysis.py::cmd_serve_trading` → `run_trading_startup_recovery`（WP-08B） |
| Single-instance protection | VERIFIED (+ real smoke) | `src/sigforge/runtime/single_instance.py`；同 data-dir 第二实例 exit 1；强杀后 stale 锁接管 |
| Periodic ledger reconciliation | VERIFIED | `trading_runtime.run_periodic_ledger_reconciliation`（`ledger_reconcile_interval_sec`，默认 300s） |
| /health environment + credential source | VERIFIED | `binance.environment/endpoint/credential_source/credential_fingerprint` |
| Soak council agents config | VERIFIED | `config/soak_testnet/agents/*.json` 三席位加载（INC-20260722-04 closed） |
| Service lifecycle tooling | VERIFIED (static/dry-run) | `scripts/ops/service_control.ps1` + idempotent `install_service.ps1` |
| Crash-drill consistency verify | VERIFIED (+ real soak data PASS) | `scripts/ops/crash_drill_verify.py`；`data/soak_testnet_v2` 无违规 |
| small_live profile | CREATED (not live) | `config/small_live/` 4 YAML；`admin live-preflight` 全项 PASS（含 L2 门禁） |

## Still NOT VERIFIED (external environment dependencies)

```text
NSSM real install / start / stop / restart / reboot drill   BLOCKED (no nssm)
S3 sleep/wake real drill                                    BLOCKED (no permission)
Binance classic testnet (testnet.binancefuture.com)          RETIRED (S1-S6 migration); fail-closed
                                                             -> P0-E1 CLOSED 2026-08-08（restart window verified;
                                                                config/soak_demo + data/soak_testnet_v2; observation approved）
Feishu production-side E2E (AES body optional)              NOT VERIFIED
Live trading (small_live first trade)                       NOT VERIFIED
```

## P2 Closure (Verification Gate F-1~F-7, 2026-08-07)

- FIXED: F-1 SUBMITTING reconciliation age-gate (60s; startup/crash = 0s),
  F-2 actual credential_source in /health, F-4 capital band 100–200,
  F-5 crash-drill positions snapshot, F-7 clean probe failure.
- DOCUMENTED: F-3 admin live-preflight production-gate notice.
- FIXED: F-6 serve-trading exit-code contract
  (`sigforge.contracts.exit_codes.ExitCode`: 0=OK, 1=UNEXPECTED_CRASH,
  2=SAFETY_BLOCK, 3=CONFIG_ERROR) + NSSM AppExit mapping
  (Default=Restart, 0=Exit, 1=Restart, 2=Exit, 3=Exit; real config dump
  verified 2026-08-08). Crash drill: force-kill worker -> auto-restart
  within 15s, crash invariants PASS. See `docs/superpowers/plans/2026-08-07-production-hardening-completion-report.md`.
- G3-R: Recovery Resilience Hardening FIXED (2026-08-08). Bounded startup
  recovery retry (error classification TRANSIENT_NETWORK / AUTH_OR_PERMISSION /
  UNKNOWN; network/unknown: 1 + 6 retries, 5/15/30/60/120/180s ~7min;
  auth: limited 3-attempt confirmation; every attempt audited, first/last error
  preserved, final failure still fail-closed) + controlled self-healing
  (`run_periodic_truth_healing`: re-runs the SAME startup-recovery path when
  truth unverified, >=5min interval, <=3/hour, audited). Safety guarantees
  unchanged: truth_verified=false -> opens_blocked=true; reconciliation must
  succeed before trading; no infinite retry; no bypass. 13 new tests PASS.
  See `docs/ops/g3-recovery-resilience-analysis.md`.

Drill evidence workflow:

```powershell
python scripts/ops/crash_drill_verify.py --data-dir <dir> --snapshot --out <before.json>
# kill/restart/reboot ...
python scripts/ops/crash_drill_verify.py --data-dir <dir> --before <before.json>
```
