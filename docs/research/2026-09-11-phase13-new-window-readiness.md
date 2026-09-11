# Phase 13 — New Window Readiness

- Date (UTC): 2026-09-11
- HEAD: `c18d5fa`

## Window Definition

```text
WINDOW_DURATION = 72 continuous UTC hours
WINDOW ID = phase13-20260911T120521Z
START = 2026-09-11T12:05:21.903884Z
END   = 2026-09-14T12:05:21.903884Z
```

Manifest: `data/microstructure_research/windows/phase13-20260911T120521Z/manifest.json`

## Collector Readiness Gate

```text
[x] collector code verified
[x] research tests PASS
[x] stale detection implemented + tested
[x] restart/dedupe tested
[x] reconnect logic documented
[x] writer liveness detection implemented + tested
[x] partition rotation unchanged/tested
[x] security boundary PASS（public data only）
[x] production dependency scan PASS
```

## Invalidating Conditions

Any interruption, stale condition, host power transition without supervised
restart, or unexplained data gap invalidates the window; a new complete 72h
window must be established.

## Status

```text
NEW 3-DAY COLLECTION: RUNNING (supervised)
Supervisor PID: 25404 (awake request held = true)
Child PID: 24468
Startup verification (at ~45s):
  websocket_connected=true
  exchange_event_advancing=true
  persisted_event_advancing=true
  heartbeat advancing=30s cadence
  stale=false / fatal=false / healthy=true
```

First supervisor attempt (`phase13-20260911T120411Z`) was marked FAILED by a
warm-up false positive (no first event yet) and is preserved as an invalid
window; the supervisor now allows a 120s startup grace before requiring
exchange events.

## Next Human Gate

```text
FINAL DATA COLLECTION AUDIT + DATASET FREEZE（after 2026-09-14T12:05:21Z）
```
