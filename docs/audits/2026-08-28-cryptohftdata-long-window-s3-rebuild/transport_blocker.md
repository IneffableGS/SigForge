# CryptoHFTData Long-Window S3 Rebuild — Transport Blocker (fail-closed)

Date: 2026-08-28 · Scope: data engineering / reality audit only

## Status

**BLOCKED, fail-closed.** No canonical dataset was published and no partial
artifacts remain. Full evidence: `transport_blocker_evidence.json`.

## What was proven

- API-key authentication and S3 credential issuance succeeded
  (`POST /s3-credentials` HTTP 200, bucket `cryptohftdata-processed`,
  `X-API-Key` observed; `transport="auto"` resolved to `s3`).
- Funding objects (`binance_futures/.../..._mark_price.parquet`) are fully
  readable through the SDK S3 `download_object` path. `probe_alternate`
  resolves both spellings:
  - pre-2026-08-19 → `.parquet.zst` (e.g. 2026-08-18, 89,229 wire bytes)
  - on/after 2026-08-19 → `.parquet` (e.g. 2026-08-22, 104,958 bytes)
- The Worker download endpoint was never called (instrumented to raise), so
  there was **no fallback to the no-key API**.

## The blocker

The S3 credentials issued by `/s3-credentials` **do not authorize the
`candles/v1/` prefix**. Direct S3 `GetObject` for candle partition keys
(`.parquet` and `.parquet.zst` spellings) and a tiny `ListObjectsV2` on
`candles/v1/binance_futures/BTCUSDT/` all returned `AccessDenied`, while the
hourly `binance_futures/` prefix is readable. Candle partitions (the modern
manifest-backed monthly objects) therefore cannot be pulled through the
API-key S3-compatible transport with the current credential scope.

## Minimal required change (per fail-closed rule)

1. Provider-side: extend the `/s3-credentials` R2 scope to include
   `candles/v1/*` (or expose the candle partition bucket). Then
   `scripts/chd_build_long_window_s3.py` can run unchanged as a fully
   authenticated-S3 build.
2. Or, with explicit approval: fetch candles through the API-key authenticated
   Worker endpoint (`get_candles`, keyed `api_key` param, no no-key fallback)
   and keep funding on S3, recording transport per data type. This satisfies
   "no no-key fallback" but not "fully S3".

No secrets were printed or persisted. No existing dataset, production code,
evaluator, Gate, evidence semantics, Frozen Zone, or user WIP was modified.
