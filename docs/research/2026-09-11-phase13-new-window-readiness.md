# Phase 13 — New Window Readiness

- Date (UTC): 2026-09-11
- HEAD: `c18d5fa`

## Window Definition

```text
WINDOW_DURATION = 72 continuous UTC hours
START = to be set at actual authorized start time
END   = START + 72h
```

No START/END is prefilled here.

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
NEW 3-DAY COLLECTION: NOT STARTED
WAITING FOR HUMAN AUTHORIZATION
```

## Next Human Gate

```text
AUTHORIZE NEW PHASE 13 72H COLLECTION
```
