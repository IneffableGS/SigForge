# H-BBO-CD Discovery Collector Restart — CHG-2026-09-021 Evidence

> **Date (UTC):** 2026-09-17
> **Gate:** Human Gate B.1 = AUTHORIZE COLLECTOR RESTART
> **Collector PID:** 13260 (parent) / 19368 (heartbeat)
> **Status:** RUNNING — 6192+ messages, 0 reconnect, 0 malformed

## 1. Fix Applied

`reconnect_attempt` resets to 0 after first successful message per connection.
Consecutive-failure budget (max 5) unchanged. Lifetime budget removed.
Verified: 3F→S→4F survives; 7F crashes fail-closed; 25 existing tests pass.

## 2. Startup Proof

- WORM check: 2026-09-17 no manifest/raw → start allowed
- Storage guard: PASS (22GB budget)
- WebSocket: CONNECTED (fstream.binance.com, BTCUSDT@bookTicker)
- Messages: 6192+ arriving
- Heartbeat: active, running=true
- Data: raw/2026-09-17/BTCUSDT.jsonl.gz (60KB), CSV.gz (23KB)
- Schema: symbol/bid/ask/T valid

## 3. Day Accounting

2026-09-17 = first full UTC day (Day 1 candidate).
2026-09-16 = IN_PROGRESS_PARTIAL_START → NON_CLEAN (not counted).
Clean UTC days: **0 / 30** (Day 1 completes at 2026-09-18T00:00:00Z).

## 4. Next Checkpoint

2026-09-18T00:00:00Z: Day 1 seal → verify clean → increment counter.
Target: 30/30 clean days → Discovery COMPLETE → Microstructure Research Unit ready.
