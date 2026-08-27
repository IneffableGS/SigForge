# CryptoHFTData Modern Long-Window Build Plan

- Date: 2026-08-27
- Scope: data engineering and source reality only. No H-XSEC OOS, Discovery,
  parameter research, Alpha scan, candidate, certification, production wiring,
  real trading, push, or PR.
- Verdict: approved for execution after environment/key transport check.

## Window

- First canonical 4h bar: `2026-04-25T00:00:00Z`.
- Last closed canonical 4h bar: `2026-08-27T04:00:00Z`.
- Next expected source boundary: `2026-08-27T08:00:00Z`, excluded.
- Expected common bars: `746`.
- Universe: the established 19 symbols.
- Required funding boundaries: `2026-04-25T00:00:00Z` through
  `2026-08-27T00:00:00Z` inclusive on 00/08/16 UTC, totaling 373 per symbol
  and 7,087 objects.

## Transport policy

The build must first read `CRYPTOHFTDATA_API_KEY` from the existing
environment. If present, it must attempt the SDK S3-compatible credential
path, including object listing. If absent, invalid, unauthorized, or
transport-broken, it may use the previously proved no-key LIVE API as fallback.
Secrets must never be printed, written to durable evidence, staged, or
committed; only boolean presence/authentication and error classes may be
recorded.

Transport choice must not alter any data semantics. The evidence must clearly
distinguish listing/existence proof from full content validation.

## Required proof

For every symbol and funding boundary:

1. required object key is derived from UTC boundary and pinned venue/data type;
2. existence is proved by trusted listing or a successful exact object read;
3. on S3, the complete object is downloaded, size-checked against listing,
   SHA-256 hashed, parsed, row-counted, schema-checked, and funding-extracted;
4. on no-key fallback, every exact object is downloaded through the SDK,
   parsed, row-validated, and funding-extracted;
5. output is exactly one causal funding row per boundary, with no forward fill
   or interpolation.

Candles are fetched with `allow_partial=False`, checked for exact bounds,
4h spacing, uniqueness, positive finite OHLC, OHLC consistency, non-negative
volume, and a 746-bar common grid.

## Publication rule

Canonical CSVs, manifest, and fingerprint are written only after all candle,
funding, object proof, grid, duplicate, gap, causal alignment, and hash checks
pass. Runtime timing remains outside the deterministic fingerprint. An
independent standard-library verifier must re-read the published data and
object-proof evidence before the dataset is accepted.
