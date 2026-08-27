# CryptoHFTData Manifest, Fingerprint, and Independent Verification Audit — Checkpoint 4

- Date: 2026-08-27
- Verdict: **PASS**
- Dataset fingerprint:
  `a43f1ad40e46596b2f716847fd371bc8e99eb687aa6a77490dd3204cca837f0d`

## Independent canonical verification

`scripts/chd_verify_bounded_e2e.py` was executed against the published files.
It intentionally avoids the canonical builder, pandas, and evaluator imports.
Using only the standard library, it re-read all 38 canonical CSVs and:

1. checked exact CSV headers, all numeric values, NaN/non-finite rejection,
   and strict timestamps;
2. checked all 19 symbols and all 54 bars per symbol;
3. checked exact start/end (`2026-08-18T00:00:00Z..2026-08-26T20:00:00Z`)
   and uninterrupted 4h continuity;
4. checked exactly 27 funding settlements per symbol on the 00/08/16 UTC
   8-hour grid;
5. checked every ISO funding timestamp against its millisecond timestamp and
   UTC timezone;
6. checked latest funding `ts <= bar ts` for all 1,026 bar alignments without
   allowing future or missing funding;
7. recomputed all 38 canonical file SHA-256 hashes and compared counts and
   bounds against manifest metadata;
8. checked source counts, exact source-object sequences, gap/duplicate/missing
   counts, SDK/workaround facts, and git HEAD metadata;
9. recomputed the deterministic fingerprint after removing audit-only
   `runtime` fields and matched both manifest and command-line expectations.

Result: `verdict=PASS`, zero problems. Evidence:
`2026-08-27-cryptohftdata-independent-verification/independent_verify_report.json`.

## Existing research loader compatibility

`scripts/chd_e2e.py` loaded all 19 symbols through the H-XSEC research file
layout and exercised the frozen evaluator mechanics at reference cell k=24,
horizon=24. Result: `PASS`, 54 common bars, 100% funding coverage, zero quality
problems, valid entry/exit bounds. It emitted no Alpha/edge statistics. Evidence:
`2026-08-27-cryptohftdata-e2e/e2e_report.json`.

## Live source-to-canonical spot check

`scripts/chd_spot_check_cryptohftdata.py` refetched fixed BTC/SOL/XRP samples
from CryptoHFTData LIVE API after canonical publication. All 9 candle samples
(first/middle/last bars) and 9 causal funding samples matched the canonical
records. Evidence:
`2026-08-27-cryptohftdata-independent-verification/spot_check_report.json`.

## Determinism statement

The fingerprint is SHA-256 over stable manifest JSON with sorted keys. The
manifest's `runtime.built_at_utc` and `runtime.elapsed_seconds` remain present
for operations but are excluded from the fingerprint computation. No wall-clock
or elapsed-time field participates in the fingerprint.
