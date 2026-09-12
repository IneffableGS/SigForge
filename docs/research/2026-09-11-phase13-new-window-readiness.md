# Phase 13 — New Window Readiness

- Date (UTC): 2026-09-11
- HEAD: `c18d5fa`

> **SUPERSEDED 2026-09-12 (corrective record).** The 72h window named below
> was marked **FAILED** at 2026-09-11T12:07:06Z: the supervisor treated a
> normal websocket reconnect (`child websocket disconnected`,
> `reconnect_count=2`) as fatal. The "RUNNING (supervised)" status that was
> recorded here at 12:06Z was therefore wrong within ~1 minute. The 72h
> acceptance window was subsequently amended to 48h and the supervisor was
> hardened; see `2026-09-12-phase13-48h-window-amendment.md` for the current
> window and the verified live state.

## Window Definition

```text
WINDOW_DURATION = 72 continuous UTC hours     (superseded: FAILED)
WINDOW ID = phase13-20260911T120521Z
START = 2026-09-11T12:05:21.903884Z
END   = 2026-09-14T12:05:21.903884Z
STATUS = FAILED (2026-09-11T12:07:06Z, reason "child websocket disconnected")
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
NEW 3-DAY COLLECTION: FAILED at 2026-09-11T12:07:06Z
Supervisor PID: 25404 (awake request held = true)
Child PID: 24468
Startup verification (at ~45s) was healthy, then the supervisor failed the
window on a normal websocket reconnect:
  websocket_connected=false   (transient reconnect, reconnect_count=2)
  exchange_event_advancing=true
  stale=false / fatal=false
  supervisor verdict: "child websocket disconnected" -> window FAILED
```

First supervisor attempt (`phase13-20260911T120411Z`) was marked FAILED by a
warm-up false positive (no first event yet) and is preserved as an invalid
window; the supervisor now allows a 120s startup grace before requiring
exchange events.

Both failures were false positives from the supervisor's own logic, not data
or host problems; they are fixed in
`2026-09-12-phase13-48h-window-amendment.md`.

## Next Human Gate

```text
FINAL DATA COLLECTION AUDIT + DATASET FREEZE（after 2026-09-14T02:40:09Z,
for window phase13-20260912T024009Z）
```
