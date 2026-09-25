# Phase 13 — Collection Window Amendment (7 → 3 continuous UTC days)

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Human Gate: acceptance window amended from 7 to 3 continuous UTC days

## Amended Window

```text
START: 2026-09-08T17:02:39Z
END:   2026-09-11T17:02:39Z
DURATION: 72 continuous hours
```

## Collector

```text
PID: 9176 (unchanged; no restart, no deletion, no data rewrite)
Process start: 2026-09-08T17:02:39.527511Z
Mode: data-only, public market data, research-only
```

## Live observation (amendment checkpoint)

```text
Uptime (at check): ~306s
Reconnects observed: 5（natural; no forced interruption）
Persisted events: 23,837
Duplicates: 0
Rejected: 0
```

## Scope (unchanged)

```text
Market: Binance USDT-M Futures (fstream public)
Symbols: BTCUSDT / ETHUSDT / SOLUSDT
Streams: @bookTicker + @trade
Schema/identity/timestamp/storage/dedupe/reconnect logic: unchanged
No alpha research / no trading / no production changes
```

## Next action

After `2026-09-11T17:02:39Z`: generate
`docs/research/2026-09-11-microstructure-data-collection-readiness-final.md`
and stop for Human review.
