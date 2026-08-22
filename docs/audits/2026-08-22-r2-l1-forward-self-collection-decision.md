# R2_L1_FORWARD_SELF_COLLECTION_DECISION

- Date: 2026-08-22; HEAD `0e8fcc3`

## 1. Status

L1_STATUS = DATA_INSUFFICIENT (certification window 2025-01-01 -> 2026-08-21).
Historical free coverage: official archive 2023-05-16 -> 2024-03-30 (verified
404 beyond); local `l1_spike_v2` 2026-08-21 engineering sample only. Paid
historical acquisition is the only route for the frozen window.

## 2. Decision (recommended)

**Primary: forward self-collection** of real Binance USDS-M futures
`bookTicker` (keyless WS, validated pipeline: WORM raw + normalized CSV,
SHA-256 manifests, day rotation, coverage/probe/audit reuse). This is the
only zero-cost, provenance-auditable, venue-native L1 route.

## 3. Minimum future collection window

- Certification probe protocol requires deterministic probes spanning the
  evaluation window + OOS boundary. Minimum window = contract evaluation
  window length (e.g., 598 days) + alignment buffer (>= 2 days).
- Proposal: window starting at T0 with T0..T0+600d coverage; final window
  definition is a human/contract decision (certification contract unchanged).

## 4. Storage (measured)

- Measured rate (partial-day run): ~1.87 GB/day for 19 symbols
  (66.6 MB / 50 min). 598-day window ~= 1.1 TB raw; with normalized/gzip
  retention plan, budget 1.5-2x headroom. EXTERNAL (disk) condition.

## 5. Collector reliability finding

The 2026-08-21 7-day collection failed after ~50 min via
`_WatchdogTimeout: no message for 10.0s` (fail-closed, data preserved).
For long-running forward collection this needs an engineering fix (watchdog
timeout/reconnect tuning) — scope: `layer1_data/sources/bookticker` (NOT
Frozen), to be scheduled under a dedicated engineering wave if approved.

## 6. Routes

1. Forward self-collection (recommended): zero cost, future windows only.
2. Paid historical (Tardis binance-futures book_ticker): only route for the
   frozen 2025-01-01 -> 2026-08-21 window -> HUMAN (purchase authorization).
3. Window redefinition: human/contract decision; certification contract not
   modified autonomously.

## 7. Gate

STOP at human decision: authorize paid historical acquisition, or approve the
forward self-collection window + storage plan (and collector reliability wave),
or redefine the certification window.

