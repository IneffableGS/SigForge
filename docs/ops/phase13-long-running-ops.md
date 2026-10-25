# Phase 13 Long-Running Accumulation — Ops

> **Retired 2026-10-25 (HG-AUDIT-1025-10).** The `SigForge-Phase13-Accumulate` task is archived and removed; see `docs/governance/2026-10-25-hg-audit-1025-10-11-task-retirement-record.md`. This runbook is kept for the historical record; do not re-register the task without a new decision.

Phase 13 is **real OOS data accumulation only**. It never validates, never
advances cycles, never claims alpha. `readiness` is a data-preparation status,
not Alpha Validity.

## Architecture

```text
Windows Task Scheduler
  SigForge-Phase13-Accumulate (6x/day, 00:15/04:15/08:15/12:15/16:15/20:15 Asia/Shanghai)
    -> scripts/phase13_accumulate.py
         startup write-path guard -> closed-bar backfill -> panel refresh
         -> integrity -> readiness -> heartbeat status.json + NDJSON
  SigForge-Phase13-Watchdog (daily x2, optional)
    -> scripts/phase13_health.py (read-only; exit 0/2/3)
```

Linux equivalent: `deploy/systemd/sigforge-phase13-accumulate.service` +
`.timer` (not activated on the current Windows host).

## Install / Register (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/phase13_register_cron.ps1
```

Idempotent: re-running replaces the same named task only.
Settings: StartWhenAvailable, WakeToRun, RestartCount=3, RestartInterval=5min,
ExecutionTimeLimit=1h, MultipleInstances=IgnoreNew, Hidden.

## Unregister (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/phase13_unregister_cron.ps1
```

Removes only `SigForge-Phase13-Accumulate`; other SigForge tasks untouched.

## Manual run

```powershell
python scripts/phase13_accumulate.py
```

Exit codes: 0 = success; 2 = retryable network/API (panel untouched, next tick
retries); 3 = integrity/security/startup-guard failure (no auto-fix, alert,
human).

## Monitor

```powershell
Get-ScheduledTaskInfo -TaskName SigForge-Phase13-Accumulate
Get-Content data/phase13_accumulation_status.json
Get-Content data/phase13_accumulation.ndjson | Select-Object -Last 5
```

## Watchdog

```powershell
python scripts/phase13_health.py --json
```

Read-only. Checks: heartbeat stale, consecutive exit=2, bar progression,
post-approval anomaly, status stale, Phase 10 hash, canonical mtime drift,
universe fingerprint, panel integrity, task state/action tamper.
Exit: 0 healthy / 2 warning / 3 alert. Writes only
`data/phase13_watchdog/health-<ts>.json` + `state.json`. Never repairs.

## Failure Matrix

| Scenario | Behavior | Recovery |
|---|---|---|
| Binance API failure | exit 2, panel/status preserved | next tick retry |
| Machine reboot | StartWhenAvailable / Persistent | sliding backfill |
| Offline for days | exit 2 each tick | backfill catches up |
| Python exception | exit != 0 recorded | next tick; watchdog alerts |
| Integrity anomaly | exit 3, no auto-fix | alert + human |
| Phase 10 hash mismatch | exit 3 | alert + human (never auto-change baseline) |
| Task deleted/disabled | watchdog alert | re-register |
| Duplicate instance | MultipleInstances IgnoreNew | ignored |

## Retry semantics

Next-tick retry only; no intra-run loops, no fake bars, no forward-fill, no
lowering of quality gates. The sliding backfill window self-heals gaps.

## Permission boundary

The accumulation process may write ONLY:
`data/ohlcv_history_phase13.db`, `data/factor_panel_phase13.db`,
`data/phase13_accumulation_status.json`, `data/phase13_accumulation.ndjson`.
Startup guard (ALLOWED/DENIED write paths) fails with exit 3 on any violation;
canonical DBs and Phase 10 files are read-only or denied.

## Rollback

- Revert the additive changes to `scripts/phase13_accumulate.py`.
- `phase13_unregister_cron.ps1` removes the task.
- Delete `scripts/phase13_health.py` / systemd artifacts (no state residue).
- Phase 13 data can be rebuilt idempotently by backfill (phase13-only).
- Canonical data is never touched.

## Troubleshooting

- `LastTaskResult = 2`: Binance unreachable; check network/proxy; next tick retries.
- `LastTaskResult = 3`: read the ndjson error; fix integrity or canonical issue; never auto-fix.
- No heartbeat: check the task is Ready and triggers are present.
- Watchdog exit 2/3: read `data/phase13_watchdog/health-<ts>.json` per-check detail.

## Linux systemd usage

```bash
sudo cp deploy/systemd/sigforge-phase13-accumulate.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sigforge-phase13-accumulate.timer
systemctl status sigforge-phase13-accumulate.timer
journalctl -u sigforge-phase13-accumulate.service
```

Timer runs at 00:15/04:15/08:15/12:15/16:15/20:15 UTC with `Persistent=true`
(missed runs are executed after boot).
