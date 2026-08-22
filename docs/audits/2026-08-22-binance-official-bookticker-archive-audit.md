# Binance Official Futures bookTicker Archive — Full Audit

- Date: 2026-08-22/23 (UTC); method: S3 archive listing (data.binance.vision),
  HTTP boundary probes, sample downloads + checksum verification + data-quality
  inspection, end-to-end pipeline validation. Read-only; no purchase, no
  credentials.
- Full machine-readable per-symbol data: `data/binance_official_bookticker_audit.json`

## 1. Symbols (19/19 present)

ADAUSDT, APTUSDT, ARBUSDT, ATOMUSDT, AVAXUSDT, BCHUSDT, BNBUSDT, BTCUSDT,
DOGEUSDT, DOTUSDT, ETHUSDT, LINKUSDT, LTCUSDT, NEARUSDT, OPUSDT, SOLUSDT,
SUIUSDT, UNIUSDT, XRPUSDT — **all 19 have bookTicker data**.

## 2-4. Coverage per symbol (identical for all 19)

| Item | Value |
|---|---|
| Earliest date | **2023-05-16** (partial day: feed starts ~11:49 UTC) |
| Latest daily file | **2024-03-30** (full day, last event 23:59:59.693Z) |
| Extended (monthly-only) | **2024-04-01 00:00:00.0Z → 06:46:50.1Z** (partial; all 19 monthly 2024-04 files exist) |
| Continuous coverage | 320 daily files per symbol, **0 missing dates within 2023-05-16..2024-03-30** |
| Common intersection (19 symbols) | **2023-05-16 → 2024-04-01T06:46:50Z** (maximal incl. partials); complete days **2023-05-17 → 2024-03-30 (319 days)** |

## 6. Missing / absent dates

- Within the daily span: **0 missing dates** (every day 2023-05-16..2024-03-30
  exists for every symbol).
- **2024-03-31**: no daily file; very likely contained in the monthly
  2024-03 archive (monthly size > sum of 30 daily files by ~1 day; UNI
  +12.9 MB, BTC +92 MB) — inferred, not directly timestamp-verified.
- **2024-04-01**: no daily file; partial day in monthly 2024-04 (verified
  timestamps: 00:00:00.0Z → 06:46:50.1Z for BTC/UNI/SUI/XRP).
- **2024-04-02 and later (incl. 2025-01-01, 2026-08-21): no data** (monthly
  2024-05+ all 404; daily 404).

## 7. Files / size

- **6,080 daily zips + 6,080 .CHECKSUM files** (320 × 19).
- Total daily zip size: **273.58 GB** (range per symbol: UNI 4.70 GB → BTC
  52.58 GB; single-day BTC ~54-136 MB, UNI ~3-13 MB).
- Monthly archives also exist for 2023-05..2024-04 (2024-04 partial).

## 8. Checksum

Every daily file has a sibling `.CHECKSUM` (format: `<sha256>  <filename>`).
Verified on sample: UNIUSDT-bookTicker-2023-05-16.zip sha256
`c1fa872a…d709` **matched**.

## 9. Timestamp units

**Milliseconds** since epoch (UTC), columns `event_time` and
`transaction_time` (e.g. `1684237789614` = 2023-05-16T11:49:49.614Z). The
Tardis CSV uses **microseconds** — a per-source mapping difference handled by
the adapter.

## 10. Ordering / duplicates / gaps (sample: UNIUSDT 2023-05-16, 238,166 rows)

- `event_time`: **0 monotonic violations**; ms-level duplicates are common
  (27,406 same-ms rows — multiple top-of-book updates per ms, expected);
  max intraday gap ~10.4 s (feed-level, below the 60 s staleness threshold).
- `update_id`: **0 duplicates/reversals**; forward jumps normal (bookTicker
  emits only top-of-book changes).
- Quotes: **0 crossed/invalid** (bid < ask for all rows).
- First-day file is a partial UTC day (feed start 11:49Z); last daily file is
  a full day.

## 11. Pipeline compatibility — YES (verified end-to-end on real data)

Official CSV schema differs from Tardis (no symbol column, `best_bid_price` /
`best_bid_qty` / `best_ask_price` / `best_ask_qty` / `transaction_time` /
`event_time`, ms timestamps, one CSV per zip). A new provider adapter
`BinanceOfficialBookTickerProvider` (commit `a3843ba`) normalizes via the
existing `QuoteSchema` (symbol injection, `ts_scale_to_ms=1`, zip
extraction). `l1_acquisition` now accepts provider instances
(`resolve_provider`). **Real-data validation**: UNIUSDT 2023-05-16 zip →
238,166 rows ingested, 0 rejected; `StoreSpreadProvider.spread_bps` real
(1.96 bps); `venue_cost_verified_from_provider` (3 probes) = **True**.
Certification chain unchanged.

## 12. Current R2 contract — NO

Current certification window **2025-01-01 → 2026-08-21** is entirely outside
the archive (latest data 2024-04-01T06:46:50Z). The official archive **cannot
satisfy the current contract**; `L1_STATUS=DATA_INSUFFICIENT` stands.

## 13. Minimal contract window satisfiable by official data

- **Maximal free window**: 2023-05-16 → 2024-04-01T06:46:50Z (19 symbols,
  partial boundaries).
- **Complete-day window**: 2023-05-17 → 2024-03-30 (**319 days × 19 symbols,
  zero gaps**) — sufficient for the certification probe protocol (≥50 OOS
  samples across 19 symbols, per-probe venue-verified spread).
- Recommended clean contract window (if redefined by human decision):
  **2023-06-01 → 2024-03-29** (clean month boundaries, full days). Any
  window within the archive works; the certification window redefinition is a
  Human Gate, not an automatic action.
- Note: the official archive is a free **cross-validation** source; Tardis
  remains the only route covering 2025-2026 (paid, Human Gate).

## Limitations

- 2024-03-31 presence inside monthly 2024-03 is **inferred from size delta**,
  not directly timestamp-verified (would require ~828 MB+ downloads).
- First/last day partiality (2023-05-16, 2024-04-01) means "complete day"
  coverage starts 2023-05-17.
- Per-symbol 2024-04-01 last timestamp verified only for BTC/UNI/SUI/XRP;
  all 19 monthly files exist with comparable sizes.
