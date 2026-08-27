# CryptoHFTData Real E2E Data Build Audit — Checkpoint 3

- Date: 2026-08-27
- Verdict: **PASS**
- Dataset root: `data/cryptohftdata_window/`
- Dataset fingerprint:
  `a43f1ad40e46596b2f716847fd371bc8e99eb687aa6a77490dd3204cca837f0d`

## Live-source facts

- Source: CryptoHFTData LIVE API, no API key present.
- SDK: `cryptohftdata` 0.7.0.
- Workaround: API base `https://api.cryptohftdata.com`, `use_jwt=False`.
- Transport: free-tier API (`api`), not a fixture or synthetic simulator.
- Venue: `binance_futures`.
- Requested window: `2026-08-18T00:00:00+00:00` through
  `2026-08-26T20:00:00+00:00`.
- Actual common candle grid: exactly the same bounds.
- Bar arithmetic: 53 four-hour intervals, therefore **54 inclusive bars** per
  symbol and 54 common-grid bars.
- Universe: all 19 requested symbols.

## Coverage and funding

For every one of the 19 symbols:

- candle rows: **54**;
- candle source-manifest gaps: **0**;
- candle continuity gaps/duplicates/common-grid omissions: **0**;
- funding rows: **27**;
- exact mark-price objects downloaded: **27**;
- missing funding boundaries: **0**;
- missing funding source objects: **0**;
- funding duplicate or boundary-grid violations: **0**.

The complete run therefore covers 1,026 canonical rows (19 × 54 candles plus
19 × 27 funding rows) and retains 513 exact mark-price source object keys.
There are 27 UTC settlements because the requested slice contains exactly 26
eight-hour intervals from 2026-08-18 00:00 through 2026-08-26 16:00.

## Fail-closed events

Two early orchestration runs stopped before publication while validating
metadata after the first symbol. They did not expose a source-data anomaly and
did not write `manifest.json` or `fingerprint.txt`. The errors were corrected
in the dedicated builder, and every cached raw artifact consumed by the final
run was checksummed and coverage-checked. No source object was silently
skipped, no funding row was forward-filled, and no candle was interpolated.

The full live download took several minutes under the free-tier 60
requests/minute limiter. Raw candles and per-month extracted funding evidence
remain under `data/cryptohftdata_window/raw/`; the canonical writer emits the
fingerprint only after all per-symbol and cross-symbol checks pass.

## Tracked evidence

- `source_provenance_summary.json` records SDK/base/JWT workaround, transport,
  exact requested/actual bounds, per-symbol counts/gaps, raw candle cache
  hashes/partitions, and all funding source object identifiers.
- `build_report.json` is a copy of the operational build report and contains
  wall-clock fields that are intentionally excluded from the fingerprint.
