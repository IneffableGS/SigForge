# R2_L1_DATA_AUDIT_REPORT

## Status: R2 = BLOCKED (external data)

L1_STATUS = DATA_INSUFFICIENT; VENUE_COST_VERIFIED = FALSE.

## Evidence (prior audits, re-affirmed)

- Required: real Binance USDS-M futures BBO (bid/ask), window
  2025-01-01 -> 2026-08-21, 19 symbols, tick-level, provenance-able.
- Official archive `bookTicker` covers only 2023-05-16 -> 2024-03-30
  (verified 404s beyond; monthly 2024-04 is a one-day stub).
- No free third-party source satisfies the window (HF/Kaggle/Archive/Zenodo
  investigated; none native Binance-futures BBO for the window).
- Commercial (Tardis binance-futures book_ticker) requires purchase.
- Realtime self-collection exists but cannot backfill the window.

## Why not automatable

Purchasing data or redefining the research window requires human decision/
budget. No fabrication, no L2/L3 substitution, no execution-PnL-as-L1.

## Minimal external condition

Human decision: (a) authorize paid L1 acquisition (e.g., Tardis), or
(b) approve a future self-collection window, or (c) redefine the certification
window. Until then R2/R3 remain BLOCKED.

