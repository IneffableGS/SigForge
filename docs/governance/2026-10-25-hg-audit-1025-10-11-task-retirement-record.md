# HG-AUDIT-1025-10 / -11 — phase13 retirement and archive of disabled scheduled tasks

> **Decision:** `docs/governance/2026-10-25-audit-recommendations-human-gate-decision.md`, items -10 and -11 (owner IneffableGS, 2026-10-25)
> **Change Ledger:** CHG-2026-10-014

## 1. phase13 accumulation retired (-10)

The phase13 4h panel accumulation (`scripts/phase13_accumulate.py`, task `SigForge-Phase13-Accumulate`) is retired. It had stopped on 2026-10-18 (last panel timestamp 2026-10-18T12:00): its guard requires the deleted `data/phase10_r1/*.db` baselines (exit 3) and its backfill called `api.binance.com`, which answers 451 here (exit 2). Restoring it would mean changing the protected guard or recreating a baseline, both rejected. 4h klines remain freely available from `data-api.binance.vision`; the panel already holds 1,144 timestamps. The script, its guard and all phase13 evidence stay unchanged; only the scheduled task is archived and removed.

## 2. Disabled tasks archived (-11)

All 17 disabled `SigForge*` tasks were exported to `data/ops/archived_tasks/<task>.xml` (local data, git-ignored) with `archive_manifest.json` (task, path, last run, last result, SHA-256 of each export; every export parsed as task XML before removal). None is restored. Re-registering one needs a new decision with its reason.

| Task | Last run | Last result | Export SHA-256 | Status |
| --- | --- | --- | --- | --- |
| `SigForge-HBboCD-Watchdog` | 2026-10-19 | 64 | `428c8a50db36` | archived; removal needs an elevated shell |
| `SigForge-Micro13-Supervisor-phase13-20260912T030116Z` | 2026-09-12 | 267014 | `529fd795236b` | archived, unregistered |
| `SigForge-Micro13-Supervisor-phase13-20260912T063744Z` | 2026-09-13 | 4 | `ada480cb2246` | archived; removal needs an elevated shell |
| `SigForge-Micro13-Supervisor-phase13-20260913T033759Z` | 2026-09-13 | 2 | `9ee97692240a` | archived, unregistered |
| `SigForge-Micro13-Supervisor-phase13-20260913T144500Z` | 2026-09-14 | 2 | `52393ef25a3c` | archived; removal needs an elevated shell |
| `SigForge-Micro13-Watchdog` | 2026-10-19 | 2 | `1a71a157420f` | archived, unregistered |
| `SigForge-NativeSoak-Daily` | 2026-10-19 | 4294770688 | `99b2be703e0f` | archived; removal needs an elevated shell |
| `SigForge-NativeSoak-DailyWatchdog` | 2026-10-18 | 0 | `36a46bc1da27` | archived; removal needs an elevated shell |
| `SigForge-NativeSoak-Drill-Day12` | 2026-08-03 | 2 | `ed509e3012df` | archived; removal needs an elevated shell |
| `SigForge-NativeSoak-Drill-Day3` | never | 267011 | `680d9fc8778d` | archived; removal needs an elevated shell |
| `SigForge-NativeSoak-Drill-Day7` | 2026-07-29 | 2 | `c7d4f901eca7` | archived; removal needs an elevated shell |
| `SigForge-P0-DailyAlpha` | 2026-07-06 | 0 | `c9b10dbf7978` | archived, unregistered |
| `SigForge-P0-FillIngest` | 2026-10-19 | 1 | `ec5d0cab412e` | archived, unregistered |
| `SigForge-P5-DailyVerify` | 2026-10-18 | 0 | `5b3355487886` | archived, unregistered |
| `SigForge-P5-Watchdog` | 2026-10-19 | 2 | `b777eceb7693` | archived, unregistered |
| `SigForge-Phase13-Accumulate` | 2026-10-19 | 2 | `c2e5ab5d94eb` | archived, unregistered |
| `SigForge-Runtime-Watchdog` | 2026-10-19 | 2 | `e3203fde00fb` | archived; removal needs an elevated shell |

Nine tasks were registered with administrator rights and refused removal from a normal session (`0x80070005`). They are disabled and cannot run. To finish, run once from an elevated PowerShell: `powershell -ExecutionPolicy Bypass -File scripts/ops/unregister_archived_tasks.ps1` (removes only archived tasks that are still disabled).

The two active collectors (`SigForge-Market-Streams`, `SigForge-Derivatives-Accumulate`) are not affected. The P5 continuity chain stays `P5_FAIL_CLOSED`; removing its disabled tasks does not reopen or rebuild it.
