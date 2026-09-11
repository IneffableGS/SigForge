# Phase 13 Failure Postmortem — L1 Collector Window

- Date (UTC): 2026-09-11
- HEAD: `c18d5fa`

## Executive Summary

The original 3-day Phase 13 window is **INVALID**. The collector process
stopped receiving/persisting data at 2026-09-09T09:56:54Z and its heartbeat
froze at 2026-09-09T10:00:30Z. OS process PID 9176 no longer exists.
Windows Kernel-Power logs show a shutdown/power transition at that time.
The collector had no supervisor and no stale-data watchdog, so the failure was
silent (last heartbeat still said `connected=true`).

## Original Window

```text
START: 2026-09-08T17:02:39Z
END:   2026-09-11T17:02:39Z (amended)
Result: INVALID（continuous coverage broken）
```

## Observed Failure

```text
last exchange event : 2026-09-09T09:56:54Z
last heartbeat      : 2026-09-09T10:00:30Z
partitions exist    : 2026-09-08, 2026-09-09 only
missing partitions  : 2026-09-10, 2026-09-11
PID 9176 state      : NOT RUNNING at inspection
```

## Evidence

- `data/microstructure_research/health/heartbeat.json` frozen at
  2026-09-09T10:00:30Z, still `connected=true`.
- Raw JSONL files last modified 2026-09-09 18:00-18:01 local
  (10:00-10:01 UTC).
- `collector.out.log` / `collector.err.log` size 0 (no exception output).
- `Get-CimInstance Win32_Process -Filter "ProcessId=9176"` → no process.
- Windows Kernel-Power events: shutdown transition 2026-09-09 18:01:25 local
  (10:01:25Z); repeated Modern Standby enter/exit cycles before and after.

## Failure Timeline (UTC)

| Point | Event |
| --- | --- |
| T0 | collector started 2026-09-08T17:02:39Z |
| T1 | websocket connected shortly after (first heartbeat) |
| T2 | first persisted events ~17:02:4xZ |
| T3 | natural reconnects observed (5 by ~17:07Z) |
| T4 | last healthy heartbeat 2026-09-09T10:00:30Z |
| T5 | last exchange event 2026-09-09T09:56:54Z |
| T6 | last persisted event ~same |
| T7 | host shutdown/power transition 2026-09-09T10:01:25Z |
| T8 | inspection 2026-09-11T11:49Z (process absent) |

## Q1–Q10

1. Failure mode: process terminated by host power transition; subsequently
   absent. **CONFIRMED**.
2. PID 9176 no longer exists; data stopped at the same time as the host
   shutdown transition. **CONFIRMED**.
3. Silent failure: YES — process died without an explicit fatal/terminal
   state from the collector's own perspective.
4. Heartbeat false-positive: YES — final heartbeat said `connected=true`
   while no exchange events advanced for ~50h.
5. Watchdog: NO stale-data detector, NO liveness threshold, NO supervisor.
6. UTC date rollover/partition bug: NOT PROVEN; partitions simply never
   advanced because no new events arrived.
7. Reconnect recovery: not applicable to termination; reconnect logic could
   not help once the process was gone.
8. stdout/stderr buffering: logs empty due abrupt process termination
   (contributing factor to diagnosis, not root cause).
9. Checkpoint/dedupe/file-lock writer stop: NOT PROVEN.
10. External factor: **CONFIRMED contributing/primary** — Windows Modern
    Standby/shutdown cycle terminated the unsuppressed session process.

## Confirmed Root Cause

```text
PHASE13 ROOT CAUSE（confirmed）:
host power/standby transition terminated the detached, unsupervised
research collector process; the collector had no independent heartbeat,
no stale-data watchdog, and no supervisor to restart it.
```

## Probable / Unknown

- Probable: window loss was compounded by Windows Modern Standby cycles.
- Unknown: exact termination signal and whether unflushed buffers were lost;
  no process exit record exists.

## Why Existing Monitoring Failed

Heartbeat was only written when events arrived; a dead stream could keep the
last `connected=true` value forever. No independent timer, no stale threshold,
no writer-liveness check, no supervisor.

## Minimal Fix

- `scripts/research/microstructure/health.py`: deterministic health state
  (`stale` after 120s without exchange events, `fatal` after 600s; writer
  stall fatal after 120s of received-without-persisted).
- Collector writes heartbeat on an independent timer even when no events
  arrive, exposes `process_alive/websocket_connected/exchange_event_advancing/
  stale/fatal`, and exits fail-closed on fatal conditions.
- Reconnect path unchanged in shape; reconnect count is now reflected in
  heartbeat even without events.

## Regression Tests

```text
tests/test_research_microstructure.py — 10 passed
includes test_phase13_stale_collector_is_not_reported_healthy,
stale→fatal, writer-stall, heartbeat-without-events
```

## Data Integrity Impact

- Collected prefix (2026-09-08, 2026-09-09) is **partial**.
- No data was deleted or rewritten.
- Original 3-day dataset = **INVALID**; must not be used as a research dataset.

## Recovery Plan

1. New 72h continuous UTC window under new Human Gate.
2. Run supervised collector with independent heartbeat/stale detection.
3. Final audit + per-partition SHA256 + dataset fingerprint.
4. Only then consider microstructure research.

## Governance Boundary

No production/Layer5/OMS/execution/governance/Experiment 0 changes; no trading;
no alpha research.
