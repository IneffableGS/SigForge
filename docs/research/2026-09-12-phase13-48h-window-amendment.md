# Phase 13 — Collection Window Amendment (72h → 48h) + Reliability Fix

- Date (UTC): 2026-09-12
- HEAD: `1fcecf3` (+ research-only working-tree changes described below)
- Human instruction: shorten the acceptance window from 72h to 48h and fix
  the failure modes so the collection does not fail again.
- Scope: research-only (`scripts/research/microstructure/**`,
  `data/microstructure_research/**`, `docs/research/**`). No production,
  Layer5, OMS, Risk, Policy, Governance or Experiment 0 changes. No trading.

## 1. Confirmed failure history (evidence, not speculation)

| Window | Start (UTC) | Ended (UTC) | Cause |
| --- | --- | --- | --- |
| original 3-day (PID 9176) | 2026-09-08T17:02:39Z | data stopped 2026-09-09T09:56:54Z, heartbeat frozen 10:00:30Z | host power-down; process gone |
| `phase13-20260911T120411Z` | 2026-09-11T12:04:11Z | 12:04:26Z | warm-up false positive (no first event yet) |
| `phase13-20260911T120521Z` | 2026-09-11T12:05:21Z | 12:07:06Z | `child websocket disconnected` — a **normal** reconnect counted as fatal |

Host evidence (Windows System log, read-only inspection):

```text
2026-09-09 18:00:59 local (= 10:00:59Z)  PID 1074 StartMenuExperienceHost
    "关闭电源: 其他(计划外)"            -> user-initiated shutdown
2026-09-11 06:08:56 / 06:13:07 / 06:14:16 local  PID 1074 MoUsoCoreWorker /
    TrustedInstaller "重启: 操作系统: 升级(计划内)" -> Windows Update restarts
current boot            : 2026-09-11 06:14:57 local (uptime 1d 4h at inspection)
available sleep states  : S0 low-power idle (Modern Standby) + hibernate
standby idle timeout    : AC 1800s / DC 900s
```

Root cause (CONFIRMED): the collection chain ran as an **unsupervised
detached process**. It had no protection against host shutdown/reboot, and
its own supervisor logic treated a normal websocket reconnect as a fatal
error. No code, schema or data-corruption defect was found.

## 2. What was fixed (48h window + hardening)

Code (research-only):

1. `supervisor.py` — reconnect tolerance 300s: a normal WS reconnect no
   longer fails the window (this exact condition killed window #3).
2. `supervisor.py` — 120s startup grace (window #2's false positive).
3. `supervisor.py` — child restart with bounded budget (10) and backoff
   instead of failing the window on the first child exit.
4. `supervisor.py` — interruption accounting: `continuous`,
   `interruptions[]`, `gap_seconds_total`, `unknown_gap_events`. A window
   that lost data can never again be presented as continuous.
5. `supervisor.py` — window length 48h, `--resume` support that preserves the
   original `start_utc` / `planned_end_utc`, atomic status writes, orphan
   child cleanup, launcher-shim pid tolerance.
6. `procutil.py` (new) — OS single-instance lock (no two supervisors/collectors
   may double-write raw evidence), pid liveness/termination, atomic JSON.
7. `watchdog.py` (new) — supervision layer that resumes the *same* RUNNING
   window after a host shutdown/reboot/standby, recording the outage first.
   It never creates a new window and never touches raw evidence.
8. `collector.py` — `flush()+fsync` on the 30s heartbeat tick, bounding data
   loss when the host is killed abruptly.

Operations:

```text
Task Scheduler: \SigForge-Micro13-Watchdog
  action        : <base python> D:\SigForge\scripts\research\microstructure\watchdog.py --once
  repeat        : every 5 minutes (indefinite)
  settings      : StartWhenAvailable=true, MultipleInstances=IgnoreNew,
                  DisallowStartIfOnBatteries=false, StopIfGoingOnBatteries=false,
                  RestartOnFailure 3x/1min, ExecutionTimeLimit PT10M
  logon type    : InteractiveToken (S4U/"run whether logged on or not" needs
                  elevation; non-elevated registration returned Access denied)
```

This replaces the previously unsupervised detached process: the supervisor
now has a scheduler-driven supervisor above it.

Tests: `tests/test_research_microstructure.py` — **24 passed** (was 13).
New coverage: 48h window bounds, reconnect tolerance, startup grace,
previous-child heartbeat rejection, launcher-shim acceptance, continuity/gap
accounting, resume selection, single-instance lock, pid liveness, watchdog
decisions (NOOP / START / terminal / ended).

## 3. Reliability drill (executed before the real window)

```text
drill window : phase13-drill-20260912T0240Z
step 1       : supervisor + collector healthy (child_reason=ok)
step 2       : supervisor tree killed; heartbeat went stale for 99s
step 3       : watchdog -> START
                 interruptions += {gap_seconds: 98.7, reason: "supervisor heartbeat stale for 99s"}
                 continuous = false
                 resumed SAME window (resumes=1), new supervisor pid 14980, verified healthy
step 4       : collector child killed
                 restart_events += {reason: "child exited code=1", gap_seconds: 27.4}
                 child respawned automatically; gap_seconds_total = 126.1
step 5       : drill window closed as status=STOPPED_FOR_TEST
                 (explicitly not a data window; excluded from the dataset)
```

The drill proves the two mechanisms that were missing: automatic recovery
after the supervisor disappears, and honest gap recording.

## 4. Window #1 abandoned — process-lifecycle failure (evidence)

The first 48h window (`phase13-20260912T024009Z`, started 02:40:09Z) was
launched from an interactive agent shell. At 02:49:54Z that supervisor's
parent process disappeared and the supervisor itself was gone:

```text
02:49:54Z  supervisor pid 32556 last heartbeat (parent 32716 no longer exists)
02:50:39Z  watchdog NOOP "supervisor alive" (heartbeat only 45s old -> within 60s)
02:55:39Z  watchdog START  -> interruption recorded, gap 344.9s
           resumed SAME window (resumes=1, new supervisor pid 30148)
02:56:39Z  resumed supervisor's first child exited code 0xC000013A
           (STATUS_CONTROL_C_EXIT: an ancestor job/console teardown killed it)
           -> restart event recorded, gap 29.7s, child respawned
```

Recorded result of that window: `continuous=false`,
`gap_seconds_total=374.6`, `interruptions=1`, `child_restarts=1`,
`resumes=1`. **The window is marked `FAILED`** and its data is preserved
unspliced (never presented as a clean 48h dataset).

Root cause (CONFIRMED): a supervisor launched as a descendant of an
ephemeral interactive session / of another task's job object is killed when
that ancestor is torn down. The watchdog correctly recovered, but recovery
costs a data gap — so the launch mechanism itself had to change.

### 4.1 Launcher hardening

- The supervisor now runs as a **Task Scheduler-owned task**
  `SigForge-Micro13-Supervisor-<window_id>` (command:
  `python supervisor.py --resume|--window-id ... [--hours 48]`), so it has no
  ephemeral ancestor: verified parent process = `svchost.exe` (Task
  Scheduler service), not a shell.
- Task definition (in code, `watchdog.supervisor_task_xml`):
  `ExecutionTimeLimit=PT0S` (unlimited — the 48h window must not be cut by the
  72h scheduler default), `MultipleInstancesPolicy=IgnoreNew`,
  `DisallowStartIfOnBatteries=false`, `StopIfGoingOnBatteries=false`,
  `AllowStartOnDemand=true`, and **no** `RestartOnFailure` so a restarted
  instance can never re-create/ resurrect an existing window.
- `supervisor.py` now refuses (exit 4) to create a window whose manifest
  already exists — no clobbering of FAILED/COMPLETE records.
- `watchdog.py` resumes a dead supervisor by starting that task (with
  `schtasks /end` first to clear a hung instance) instead of `Popen`.
- Proof that updating a task definition does not disturb a running instance
  was established with a throwaway probe task before touching the live one;
  the live supervisor (pid 4900) survived the definition update.

## 5. Live window (48 continuous UTC hours)

```text
window_id  = phase13-20260912T030116Z
start_utc  = 2026-09-12T03:01:16Z
end_utc    = 2026-09-14T03:01:16Z   (48h)
manifest   = data/microstructure_research/windows/phase13-20260912T030116Z/manifest.json
```

Verified at start-up (real evidence from `health/supervisor.json` and
`health/heartbeat.json`):

```text
supervisor_pid          = 4900  (parent = svchost.exe / Task Scheduler)
child_pid               = 37288 (== heartbeat pid; direct interpreter, no shim)
awake_request_held      = true
supervisor checked_at   = 11:02:32 local, 15s cadence advancing
persisted_count         = 1987 after 87s, duplicates 0
raw partitions growing  = BTCUSDT/ETHUSDT/SOLUSDT bbo+trade (2026-09-12)
continuous              = true, gap_seconds_total = 0.0, interruptions = [], restarts = 0
watchdog decision       = NOOP "supervisor alive"
duplicate supervisor    = refused (exit 3, single-instance lock held)
```

## 6. Residual risk (stated honestly)

1. **Host shutdown/reboot cannot be prevented by software.** If the machine is
   powered off, restarted (e.g. Windows Update) or left logged off, the window
   loses data; the watchdog resumes within ≤5 minutes but the window is then
   marked `continuous = false` and can never be presented as a clean 48h
   dataset. A clean 48h requires the host to stay powered on and logged on.
2. Modern Standby (S0) can still freeze the process; the awake request is held
   but it cannot override a user-initiated power action.
3. The watchdog runs under the interactive user token; supervision pauses
   while nobody is logged on. Elevation would allow S4U (`run whether the user
   is logged on or not`) — not authorized in this phase.
4. A Binance-side outage longer than 600s makes the child exit fail-closed; the
   supervisor restarts it and records the gap. The window then becomes
   non-continuous rather than silently incomplete.
5. Optional mitigations that need separate Human authorization: Windows Update
   active-hours policy, elevated S4U task, or a second collection host.

## 7. Governance boundary

Research-only data collection. No production/Layer5/OMS/execution/governance/
Experiment 0 changes, no configuration or registry changes, no trading, no
orders, no account/leverage/position interaction, no push, no PR. The two
failed 72h windows and the drill window are preserved untouched in
`data/microstructure_research/windows/`.

## 8. Next Human Gate

```text
after 2026-09-14T02:40:09Z:
  FINAL DATA COLLECTION AUDIT + DATASET FREEZE
    - per-partition SHA256 + deterministic fingerprint
    - coverage / gap / timestamp / event-identity audit
    - continuity verdict (clean 48h vs. interrupted)
  then, separately:
  AUTHORIZE MICROSTRUCTURE ALPHA RESEARCH
```

Monitoring commands (read-only):

```powershell
Get-Content D:\SigForge\data\microstructure_research\health\supervisor.json
Get-Content D:\SigForge\data\microstructure_research\health\heartbeat.json
Get-Content D:\SigForge\data\microstructure_research\logs\current_window_id.txt
Get-Content D:\SigForge\data\microstructure_research\windows\phase13-20260912T030116Z\manifest.json
schtasks /query /tn "SigForge-Micro13-Supervisor-phase13-20260912T030116Z" /fo LIST /v
schtasks /query /tn "SigForge-Micro13-Watchdog" /fo LIST /v
Get-Content D:\SigForge\data\microstructure_research\logs\watchdog.jsonl -Tail 5
```
