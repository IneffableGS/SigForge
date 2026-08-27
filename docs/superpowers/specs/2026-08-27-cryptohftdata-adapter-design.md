# CryptoHFTData → Canonical Research Dataset — Design Spec

- Date: 2026-08-27
- Status: APPROVED (user approved Approach A and full mainline execution)
- Scope: research data infrastructure only. NOT production. No trading.
- Source audit: `docs/audits/2026-08-27-cryptohftdata-source-audit/evidence.json`

## 1. Goal

Decouple the research data layer from the fixed `data/r3_window` dataset by
adding an independent, research-scope adapter:

`CryptoHFTData (binance_futures) → canonical research dataset`

The canonical dataset must be consumable by the existing H-XSEC-4H research
loader/evaluator contract without modifying any evaluator, cost model, Gate,
Frozen Zone, or production code. The old `data/r3_window` dataset and its
fingerprint stay byte-identical and untouched. No new Alpha Discovery is run.

## 2. Constraints (hard)

1. `data/r3_window` must not be modified; frozen fingerprint
   `1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822` stays.
2. New data lives ONLY in `data/cryptohftdata_window/`.
3. Pin `cryptohftdata==0.7.0` and apply the verified
   `base_url="https://api.cryptohftdata.com"` workaround (SDK 0.7.0 bug).
4. Candles use the CryptoHFTData manifest-backed candle endpoint.
5. Funding is extracted from mark_price boundary-hour objects (00/08/16 UTC),
   one row per 8h settlement, strictly causal (latest funding ts <= bar ts).
6. Output is an r3-compatible canonical layout + manifest + SHA-256
   fingerprint.
7. All external data acquisition is fail-closed: missing object, gap,
   duplicate, or unknown coverage => hard error, no partial canonical output.
8. No full mark_price raw mirror: only extracted funding rows are kept as
   raw provenance (per symbol-month Parquet), plus source candle frames.
9. No production/Frozen/Gate/evaluator/cost/evidence changes; no real
   trading; no push.
10. No H-XSEC Discovery, no parameter research, no Wave/Sprint/backlog.
11. Default transport is the no-key API path; key/S3 is an optional
    optimization interface and must never be assumed.
12. USER WIP (docs/ops/native-soak-incident-log.md and listed untracked
    files) must remain unchanged.

## 3. Architecture

### 3.1 Components

New research-scope package `src/sigforge/research_data/` (not imported by any
production module):

- `research_data/cryptohftdata.py` — pinned SDK wrapper (`CryptoHFTDataSource`):
  - version pin check (`cryptohftdata==0.7.0`),
  - base_url workaround client construction,
  - discovery (exchanges / exchange info / symbols),
  - candle manifest + per-symbol 4h coverage probe,
  - candle fetch with validation (non-empty, columns, sorted, no duplicate
    timestamps, 4h spacing, OHLCV sanity),
  - funding fetch: exact object keys for boundary hours
    (`{exchange}/{date}/{HH}/{SYM}_mark_price.parquet`), fail-closed on
    missing objects, extraction of one `(boundary_ms, funding_rate)` row per
    8h settlement,
  - transport selection: `auto` (S3 when `CRYPTOHFTDATA_API_KEY` present,
    else API), explicit `api`/`s3` override.
- `research_data/canonical.py` — canonical dataset logic (pure, testable):
  - 19-symbol universe constants and r3-compatible layout constants,
  - common-grid construction (intersection across symbols, sorted),
  - funding extraction from a mark_price hour frame,
  - causal funding alignment (latest ts <= bar ts),
  - canonical manifest builder (frozen shape + source metadata) and
    fingerprint (SHA-256 of sort-keys JSON),
  - canonical validator (bars: duplicates/gaps/OHLCV sanity/coverage;
    funding: grid alignment/duplicates/coverage; fail-closed),
  - canonical dataset writer (CSVs + manifest.json + fingerprint.txt).

Scripts (thin CLI over the package):

- `scripts/chd_source_audit.py` — reproducible source audit probe.
- `scripts/chd_build_canonical.py` — build the canonical dataset
  (incremental, resumable; bounded real-data runs via `--limit-days` /
  `--limit-symbols` for E2E).
- `scripts/chd_verify_canonical.py` — independent re-read, fingerprint
  recomputation, and validation.
- `scripts/chd_e2e.py` — real-data E2E through the r3-compatible
  loader/evaluator contract (mechanics only; no research statistics).

### 3.2 Data flow

```
CryptoHFTData API (binance_futures)
  ├─ get_candles (manifest monthly Parquet, SHA-256 validated)
  │    → raw/candles/{SYM}USDT-4h.parquet          (source frames, compact)
  ├─ mark_price boundary-hour objects (00/08/16 UTC)
  │    → raw/funding/{SYM}USDT-{YYYYMM}.parquet    (extracted funding rows only)
  │
  ▼
canonical/:
  ├─ {SYM}USDT-klines-4h.csv       (timestamp,open,high,low,close,volume)
  ├─ funding/{SYM}USDT.csv         (funding_time_ms,timestamp_utc,funding_rate)
  ├─ manifest.json                 (frozen shape + source metadata)
  ├─ fingerprint.txt               (SHA-256 of manifest.json)
  └─ build_report.json / verify_report.json
```

### 3.3 Canonical manifest shape

Same family as the r3 panel manifest (r3-compatible):

```json
{
  "dataset": "panel-19x4h-cryptohftdata-window",
  "timeframe": "4h",
  "symbols": {
    "BTCUSDT": {"rows": 744, "first_ts_ms": 1777593600000, "last_ts_ms": ..., "sha256": "..."}
  },
  "funding": {
    "BTCUSDT": {"rows": 375, "sha256": "..."}
  },
  "source": {
    "provider": "cryptohftdata",
    "sdk_version": "0.7.0",
    "exchange": "binance_futures",
    "interval": "4h",
    "funding_hours_utc": [0, 8, 16],
    "window_start_utc": "2026-04-25T00:00:00Z",
    "window_end_utc": "2026-08-26T20:00:00Z",
    "common_grid_bars": 744
  }
}
```

Fingerprint = SHA-256 of `json.dumps(manifest, sort_keys=True)` (same method
as the existing `_dataset_fingerprint_manifest`).

## 4. Funding semantics (must match r3)

- Funding settles on an 8h UTC grid: 00:00 / 08:00 / 16:00.
- Boundary hour H on day D: object `binance_futures/{D}/{H:02d}/{SYM}_mark_price.parquet`.
- Extraction: rows where `next_funding_time == H + 8h`; keep the last row;
  emit `(H_ms, float(funding_rate))`. Validate `next_funding_time - H ==
  28_800_000 ms` and finite rate, else fail closed.
- Alignment (unchanged r3 rule): for bar ts B, aligned rate = latest funding
  row with `funding_time_ms <= B`; `None` if none → evaluator fails closed.
- Missing boundary object, duplicate boundary, or non-monotonic funding =>
  build fails; no canonical output.

## 5. Candle semantics

- Source: `get_candles(exchange, symbol, "4h", start, end, allow_partial=False)`.
- Canonical bar row: `timestamp=open_time`, `open/high/low/close`,
  `volume=base_volume` (all floats).
- Validation: non-empty; strictly increasing timestamps; no duplicates;
  spacing == 4h within window; OHLCV positive; high >= max(open,close);
  low <= min(open,close); volume >= 0.
- Common grid: intersection of per-symbol timestamps (same as r3).

## 6. Error handling (fail-closed)

- SDK version != 0.7.0 => `SdkCompatibilityError` (stop).
- Candle manifest/gap/watermark violation => error (SDK default).
- Missing funding object / unparseable rate / wrong funding interval => `MissingDataError` (stop).
- Destination guard: refuse to build into `data/r3_window` or any path
  containing it; refuse existing non-empty dest unless `--force-rebuild`.
- Any validation failure => no `manifest.json`/`fingerprint.txt` written
  (atomic-ish: write to temp dir then rename).

## 7. Testing

Unit tests (no network):
- SDK pin + base_url workaround defaults.
- Funding object key format and funding extraction (synthetic frames).
- Missing funding object => fail-closed error.
- Candle validation rejects duplicates/gaps/nonpositive OHLCV.
- Common grid intersection; canonical manifest shape; fingerprint stability.
- Causal funding alignment; validator rejects early-bar funding gap.
- r3 fingerprint regression: recompute r3 manifest fingerprint from
  `data/r3_window` and assert the frozen value (skipped when data absent).
- No production imports from `research_data` modules; dest guard rejects
  `data/r3_window`.

Real-data E2E (bounded, no mocks):
- Full 19-symbol candle pull for the common window + boundary-hour funding
  for a bounded real sub-window (or full window if time allows), canonical
  build, independent verification, fingerprint, and a loader/evaluator
  mechanics check. Report explicitly whether the FULL window funding is
  complete or pending (no-key path is long).

## 8. Commit plan

1. `audit(research): cryptohftdata data source / API reality audit` — DONE (`d8b577b`).
2. `docs(research): cryptohftdata adapter spec + implementation plan`.
3. `feat(research): cryptohftdata adapter + canonical dataset builder` (+ tests).
4. `research: cryptohftdata real-data E2E + canonical dataset fingerprint`.
5. `audit(research): cryptohftdata final reality / integration audit`.

## 9. Non-goals

- No new Alpha Discovery, no parameter research, no Wave/Sprint/backlog.
- No production wiring, no layer1_data changes, no evaluator/cost/Gate
  changes, no L1 venue-spread claims.
- No full mark_price raw mirror.
- No push, no real trading.

## 10. Execution amendment A — bounded live E2E (2026-08-27)

The originally planned full modern funding window remains an optional future
build. The execution required by the current mainline is a strictly bounded,
independent dataset:

- requested candles/funding window:
  `2026-08-18T00:00:00Z .. 2026-08-26T20:00:00Z` inclusive at bar boundary;
- venue: `binance_futures`;
- universe: all 19 symbols (`ADA`, `APT`, `ARB`, `ATOM`, `AVAX`, `BCH`,
  `BNB`, `BTC`, `DOGE`, `DOT`, `ETH`, `LINK`, `LTC`, `NEAR`, `OP`, `SOL`,
  `SUI`, `UNI`, `XRP`);
- interval: 4h;
- destination: `data/cryptohftdata_window/`.

The larger window audited previously is provenance context only and must not be
reused as this E2E result. Raw cache filenames must bind the exact UTC
start/end dates so the bounded run cannot silently consume another coverage.
Funding must be fetched only from each exact required 00/08/16 UTC boundary
object; every source object key, HTTP status, byte length (when available),
and row count must be retained in build evidence. Canonical manifest evidence
must include requested/actual bounds, counts, gaps, missing-object count,
source object identifiers, git HEAD, deterministic file hashes, and a stable
dataset fingerprint derived without wall-clock/runtime fields.
