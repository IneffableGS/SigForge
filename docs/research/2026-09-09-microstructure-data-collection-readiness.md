# L1 BBO / Trades Forward Data Collection — Readiness

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Phase: 13 — DATA ACQUISITION ONLY
- Classification: **PARTIALLY READY**（collector validated on live public
  stream; required 7 continuous UTC-day window not yet completed）

## 1. Mission

Build a real, resumable, auditable forward L1 BBO + Trades dataset for future
microstructure research. No alpha, no trading.

## 2. Source

```text
Exchange: Binance USDT-M Futures (fstream)
Endpoint: wss://fstream.binance.com/public/stream
Authentication: NONE (public market data only)
```

## 3. Stream definitions

```text
<SYMBOL>@bookTicker  -> L1 BBO
<SYMBOL>@trade       -> trades
Symbols: BTCUSDT / ETHUSDT / SOLUSDT
```

## 4. Symbol scope

Fixed: BTCUSDT, ETHUSDT, SOLUSDT（futures only）

## 5. Event schema

Normalized event fields:

```text
event_id / symbol / market / event_type
exchange_event_time_ms / transaction_time_ms / local_receive_time_ms
update_id (BBO) / trade_id (trade)
bid_price / bid_qty / ask_price / ask_qty (BBO)
price / quantity / maker_flag (trade)
```

Raw JSON event is not discarded (normalized files are derivations).

## 6. Timestamp semantics

```text
exchange_event_time_ms = exchange event time (E/T)
local_receive_time_ms  = local machine receive time (latency only)
UTC only; never substitute local time for exchange time
```

## 7. Storage

```text
data/microstructure_research/raw/futures/
  {SYMBOL}/{YYYY-MM-DD}/{bbo,trade}.jsonl
Audits: data/microstructure_research/audits/
```

## 8. Checkpoint

Checkpoint = per-partition event-id scan on open (idempotent dedupe after
restart). `event_id`:

```text
BBO:   futures|bbo|{symbol}|{update_id}
Trade: futures|trade|{symbol}|{trade_id}
```

## 9. Reconnect

Research collector reconnects softly with 2s backoff and counts reconnect
events. Real reconnect not yet observed in the short window; state machine is
unit-tested with fixtures.

## 10. Restart

Restart idempotency covered by research test
`test_restart_dedupes_from_partition`（same partition, no duplicate append）.

## 11. Data quality (preflight live run, ~55s)

```text
Received:   11,519
Persisted:  11,508 (BTC 3,653 BBO + 354 trade; ETH 4,570 BBO + 911 trade;
                   SOL 1,780 BBO + 240 trade)
Duplicates: 0
Rejected:   0
Invalid BBO:0
Missing timestamps: 0
Reconnects: 0
```

## 12. Coverage

```text
Calendar duration: ~55s (preflight only)
Connected duration: ~55s
Required 7-day window: NOT YET COMPLETED
```

## 13. Gaps

No observed gaps in preflight. Full gap policy requires the 7-day window and
distinguishes NO TRADE vs NO STREAM.

## 14. Fingerprints

Per-partition SHA256 recorded in
`data/microstructure_research/audits/preflight-2026-09-09.json`.
Dataset-level fingerprint requires frozen 7-day partitions (future).

## 15. Security boundary

No API key/secret/trading permission used. Collector imports only public
websocket/JSON/stdlib; no order/OMS/Layer5 client.

## 16. Production boundary

```text
Research collector: scripts/research/microstructure/
Does not participate in production execution graph
No production code changed
```

## 17. Tests

```text
tests/test_research_microstructure.py — 6 passed
Covers: parse BBO/trade, invalid bid>ask, missing trade id, duplicate,
restart dedupe, malformed JSON
```

## 18. Limitations

- 7 continuous UTC days not collected yet.
- Simulated restart/reconnect tests only; no real disconnect yet.
- No dataset-level freeze/fingerprint yet.

## 19. Research readiness

```text
Collector: validated on live public stream
Data: PARTIALLY READY
Microstructure alpha: NOT evaluated
```

## 20. Next Human Gate

```text
AUTHORIZE EXTENDED L1 DATA COLLECTION (7 continuous UTC days)
或 AUTHORIZE MICROSTRUCTURE ALPHA RESEARCH（仅在 7-day data ready 后）
```

## Verification

```text
Production code changed: NO
Experiment 0/1/1B/basis-v1/Phase12 results changed: NO
Layer5/OMS/execution/governance/registry/watcher: NO
Listener-for-trading / order / proposal / approval: NO
Push/PR: NO
New research files: scripts/research/microstructure/*, tests, audit/doc
```
