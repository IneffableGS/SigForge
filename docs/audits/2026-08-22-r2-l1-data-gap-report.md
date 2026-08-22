# R2_L1_DATA_GAP_REPORT

- Date: 2026-08-22; HEAD `a0eff20`

## Status

L1_STATUS = DATA_INSUFFICIENT (unchanged). R2 = BLOCKED (external data).

## Exact missing window / universe / fields

- Window: 2025-01-01 00:00 UTC -> 2026-08-21 23:59 UTC (598 days)
- Universe: 19 symbols (ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT,
  ETH, LINK, LTC, NEAR, OP, SOL, SUI, UNI, XRP)
- Required fields: exchange-native best_bid_price, best_bid_qty,
  best_ask_price, best_ask_qty, event_time (ms, UTC), local_receive_time;
  real Binance USDS-M futures BBO (bookTicker), tick/event level
- Provenance: provider/venue/data-type/acquisition metadata + SHA-256

## Available local coverage

- `data/l1_spike_v2/raw/2026-08-21/*.jsonl.gz`: 19 symbols, real native
  `@bookTicker` (u/s/b/B/a/A/E), 2026-08-21 only (single boundary day, small
  sample ~1.54MB). Engineering evidence; validates zero-cost self-collection
  pipeline; does NOT cover the certification window.

## Available public coverage

- Official archive `futures/um/{daily,monthly}/bookTicker`:
  2023-05-16 -> 2024-03-30 (daily), monthly 2024-04 = one-day stub;
  verified 404 for 2025-01-01 (daily + monthly) on 2026-08-22.
- No free third-party dataset covers Binance USDS-M futures native BBO for
  the window (HF/Kaggle/Archive/Zenodo/GitHub investigated).

## Why execution fills cannot substitute for L1

- Fills are trade prints, not venue BBO; no bid/ask depth/spread evidence.
- P3/P4 fills are tiny samples (0.06 SOL x4) on one symbol, execution PnL is
  execution infrastructure evidence only, never alpha/L1/venue-cost evidence.

## Acquisition routes

1. Paid: Tardis binance-futures book_ticker (fields/window/universe verified
   feasible; license/retention to confirm) -> EXTERNAL_PURCHASE_REQUIRED.
2. Forward self-collection: validated (l1_spike_v2); covers only future
   windows; minimum future window = certification window length + buffer.
3. Window redefinition: human decision only (would change the certification
   contract's historical requirement).

## Recommendation

Keep L1_STATUS = DATA_INSUFFICIENT; R3-R7 NOT_REACHED. Next human decision:
(a) authorize paid acquisition, (b) approve forward self-collection window,
or (c) redefine the certification window.

