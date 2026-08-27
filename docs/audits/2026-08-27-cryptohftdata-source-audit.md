# CryptoHFTData Data Source / API Reality Audit

- Date: 2026-08-27
- Scope: Alpha Discovery data infrastructure — CryptoHFTData adapter feasibility (research only)
- Classification: Data Source / API Reality Audit (Phase 1 of the CryptoHFTData integration mainline)
- Status: COMPLETE — no blockers found for the research-scope adapter

## 1. Purpose

Before designing any adapter, this audit verifies, against the live API (not
documentation assumptions), what CryptoHFTData actually offers for the
19-symbol 4h research panel currently served by `data/r3_window`:

1. SDK/API identity, version, and authentication model.
2. Exchange/symbol discovery and the 19-symbol universe on candidate venues.
3. 4h candle coverage, gaps, schema, and checksum/watermark behavior.
4. Funding-rate availability and the exact path to obtain it.
5. Rate limits and realistic download cost for the modern window.
6. Contract mapping from CryptoHFTData columns to the existing canonical
   research dataset contract.

All probes below were executed against the live API on 2026-08-27. No
synthetic or mocked data was used. No production code was touched.

## 2. Source identity and SDK

- Package: `cryptohftdata==0.7.0` (PyPI, official package).
- API base: `https://api.cryptohftdata.com/v1`.
- Auth: optional `CRYPTOHFTDATA_API_KEY` / `X-API-Key`. Free tier works
  without a key at 60 requests/min/IP. An API key enables S3 bulk transport
  and removes the free-tier pacing.
- SDK bug (verified): the default client `base_url` is
  `https://api.cryptohftdata.com/v1`, but `HTTPClient.get` also prepends
  `v1/` to every endpoint, producing `/v1/v1/...` and a 404
  (`DataNotFoundError`) for every `get_*` call. Verified workaround:
  construct the client with `base_url="https://api.cryptohftdata.com"` and
  `use_jwt=False`; after that, live candle and mark-price downloads succeed.
  The adapter MUST pin `cryptohftdata==0.7.0` and apply this workaround.

## 3. Exchange / symbol discovery (live)

`list_exchanges()` returns 15 exchanges. For the 19-symbol H-XSEC universe
(ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT, ETH, LINK, LTC, NEAR,
OP, SOL, SUI, UNI, XRP), `binance_futures` is the venue with all 19 symbols
as `{SYM}USDT` and full 4h coverage (Section 4). Representative candle symbol
counts from `list_symbols(..., data_type="candles")`:

| exchange | candle symbols |
|---|---:|
| binance_futures | 880 |
| binance_spot | 1447 |
| bybit | 1085 |
| okx_futures | 453 |
| hyperliquid_futures | 369 |
| bitget_futures | 838 |
| kraken_derivatives | 592 |
| bitmex | 158 |
| aster_futures | 592 |

`binance_futures` `get_exchange_info` reports supported data types: candles,
trades, orderbook, ticker, mark_price, open_interest, liquidations.

## 4. 4h candle coverage (live manifest probes)

Candles are served from manifest-backed monthly Parquet parts. Each manifest
declares per-interval coverage (`first_open_time`, `last_open_time`,
`gap_count`, `row_count`, `contiguous_through`). All 19 symbols were probed
on `binance_futures`:

- Every symbol has 4h candle partitions with `gap_count == 0`.
- Individual symbols start as early as 2026-01-22 (BCH); the common start is
  set by DOGE/ETH/NEAR/XRP at **2026-04-25 00:00:00 UTC**.
- The common end is set by LINK/LTC/NEAR/OP/SOL/SUI/UNI/XRP at
  **2026-08-26 20:00:00 UTC**.
- Common modern window: **2026-04-25 00:00 UTC .. 2026-08-26 20:00 UTC**
  (~744 4h bars per symbol; exact count computed at build time).
- Per-symbol 4h coverage table (live, 2026-08-27):

| symbol | partitions | 4h first (UTC) | 4h last (UTC) | gaps |
|---|---:|---|---|---:|
| ADAUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| APTUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| ARBUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| ATOMUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| AVAXUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| BCHUSDT | 8 | 2026-01-22 00:00 | 2026-08-27 00:00 | 0 |
| BNBUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| BTCUSDT | 7 | 2026-02-22 00:00 | 2026-08-27 00:00 | 0 |
| DOGEUSDT | 5 | 2026-04-25 00:00 | 2026-08-27 00:00 | 0 |
| DOTUSDT | 6 | 2026-03-25 00:00 | 2026-08-27 00:00 | 0 |
| ETHUSDT | 5 | 2026-04-25 00:00 | 2026-08-27 00:00 | 0 |
| LINKUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| LTCUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| NEARUSDT | 5 | 2026-04-25 00:00 | 2026-08-26 20:00 | 0 |
| OPUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| SOLUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| SUIUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| UNIUSDT | 6 | 2026-03-25 00:00 | 2026-08-26 20:00 | 0 |
| XRPUSDT | 5 | 2026-04-25 00:00 | 2026-08-26 20:00 | 0 |

Note: per-symbol last bars at 2026-08-27 00:00 are excluded from the common
window because the shortest symbol coverage ends 2026-08-26 20:00.

Candle schema (verified from a live 4h fetch):
`symbol, interval, open_time, close_time, open, high, low, close,
base_volume, quote_volume, trade_count, taker_buy_base_volume,
taker_buy_quote_volume, origin, source_interval`. Prices are decimal strings
in Parquet, converted to numeric by the SDK; `origin` is `exchange`.

The SDK `get_candles` validates manifest coverage and is fail-closed on
coverage gaps/watermark expiry (`allow_partial=False` default).

## 5. Funding availability (live probes)

There is no dedicated funding archive: `funding_rates` is listed as a
data-type suffix but its archive objects return HTTP 404. Funding must be
extracted from the **mark_price event stream**:

- Columns: `received_time` (ns), `event_time` (ms), `symbol`, `mark_price`,
  `index_price`, `estimated_settle_price`, `funding_rate`,
  `next_funding_time` (ms).
- Funding settles on an 8h UTC grid (00:00 / 08:00 / 16:00); within an hour
  object, rows carry `next_funding_time = boundary + 8h` for the rate in
  effect after that boundary.
- Verified live: 2026-04-25 00:00 object exists (89,016 bytes) and
  2026-08-26 20:00 object exists (97,645 bytes); single-day samples for
  2026-05-01 (86,386 rows), 2026-06-01 (86,289 rows), 2026-07-01 (85,973
  rows), and 2026-08-20..08-23 (333,763 rows) all returned funding_rate.
- The SDK `get_mark_price` downloads ALL 24 hourly objects per day in a
  range and silently skips missing objects (returns `None` per missing
  file); it is NOT fail-closed by itself. The adapter must request exact
  object keys for the 00/08/16 boundary hours and treat any missing object
  as a hard error.

## 6. Download cost / rate limits (measured)

- Free tier: 60 requests/min/IP; SDK paces to 1.0 s minimum between
  requests. Measured end-to-end latency on the download endpoint was
  ~2.5-3.5 s per hourly object.
- Full-window funding (19 symbols x 2026-04-25..2026-08-26, boundary hours
  00/08/16 only) = 7,068 hourly objects. At the measured free-tier rate this
  is ~5-6 hours one-time.
- Full-window funding with all 24 hours/day would be 56,544 objects
  (~40+ hours free tier) — unnecessary for the 8h funding grid.
- Candles are manifest-backed monthly Parquet: 19 symbols x ~5-8 parts ≈ 133
  files, cheap on the free tier (~10-20 minutes).
- With `CRYPTOHFTDATA_API_KEY`, S3 bulk transport is available; the same
  7,068 object keys can be fetched in parallel in minutes. The adapter
  defaults to the no-key path and enables the key/S3 path when the key is
  present. No key is assumed.

## 7. Contract mapping to the canonical research dataset

The canonical dataset emitted by the adapter must satisfy the existing
research loader contract used by H-XSEC scripts (`OHLCVBar` +
`evaluate_signal_array` / `funding_bps_per_bar`):

| canonical artifact | source | notes |
|---|---|---|
| `{SYM}USDT-klines-4h.csv` (`timestamp,open,high,low,close,volume`) | CHD candle frame | `timestamp` = `open_time` (ms UTC); `volume` = `base_volume` |
| `funding/{SYM}USDT.csv` (`funding_time_ms,timestamp_utc,funding_rate`) | CHD mark_price funding rows | one row per 8h boundary; rate in effect after boundary |
| `manifest.json` | build-time | frozen shape (symbols rows/first/last/sha256 + funding rows/sha256) + source metadata |
| `fingerprint` | build-time | SHA-256 of canonical manifest JSON (sort_keys) |

Funding alignment semantics (unchanged): for bar timestamp B, the aligned
rate is the latest funding row with `funding_time_ms <= B`; a missing rate
is `None` and the evaluator fails closed.

## 8. Conclusions / decisions

1. CryptoHFTData is a REAL, currently-serving source for the modern 4h panel
   and funding on `binance_futures`; no blocker for a research-scope adapter.
2. Primary venue: `binance_futures`; primary window:
   `2026-04-25T00:00:00Z .. 2026-08-26T20:00:00Z` (all 19 symbols, 0 gaps).
3. Funding is extracted from mark_price boundary-hour objects (00/08/16
   UTC), one row per 8h settlement, fail-closed on missing objects.
4. The no-key path is the default; key/S3 is an optional optimization.
5. The old `data/r3_window` dataset and its fingerprint are untouched; the
   new dataset lives in a separate `data/cryptohftdata_window/` directory.

## 9. Evidence

Machine-readable probe evidence: see
`docs/audits/2026-08-27-cryptohftdata-source-audit/evidence.json`.
