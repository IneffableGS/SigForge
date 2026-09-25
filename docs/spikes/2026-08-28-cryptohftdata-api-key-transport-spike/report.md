# CryptoHFTData API-Key Transport Spike — Report

Date: 2026-08-28 · Scope: transport capability proof only (no data rebuild, no OOS/Discovery/research)

## Verdict

- **authenticated**: `true`
- **transport**: `s3` (API-key → `POST /s3-credentials` → S3-compatible R2 transport)
- **fallback to no-key Worker endpoint**: `false` (instrumented: `_download_object_via_api` was never called on the keyed path)
- **A/B result**: API-key/S3 is clearly faster for object reads and throughput on a 9-object closed window
- **Error rate**: 0 failures / 0 429s on both transports
- **Recommendation**: S3 transport is real and faster; long-window rebuild via API-key S3 is justified, **but** the repo adapter's exact-key S3 proof does not handle pre-2026-08-19 `.parquet.zst` spellings (see Limitations). Await explicit instruction before any rebuild.

## Setup

- SDK: `cryptohftdata==0.7.0` (pinned by `pyproject.toml` `research-data` extra), Python 3.11.9
- Adapter: `sigforge.research_data.cryptohftdata.CryptoHFTDataSource`
- Harness: `scripts/spike_cryptohftdata_api_key_transport.py`; evidence: `evidence.json` (same dir)
- Window (tiny, closed): `binance_futures`, 2026-08-22, boundary hours 00/08/16 UTC, symbols BTCUSDT/SOLUSDT/XRPUSDT, `mark_price` objects (9 objects, ~889 KB)
- The API key was read from the environment / Windows User scope, held in memory only, redacted from logs and outputs, and never persisted. Evidence file verified to not contain the secret.

## Transport definitions (SDK 0.7.0 source)

| Transport | Mechanism |
|---|---|
| API | `https://api.cryptohftdata.com` JSON endpoints + Worker `GET /download` |
| no-key API | No auth; free tier 60 req/min/IP; SDK paces keyless downloads (~1 s/request, `max_workers=1`) |
| API-key authenticated API | `X-API-Key` header on JSON endpoints (`use_jwt=False`); keyed `GET /download` uses `api_key` query param |
| S3-compatible transport | `POST /s3-credentials` (with `X-API-Key`) → short-lived R2 credentials (~4 h TTL) → SigV4-signed `ListObjectsV2`/`GetObject` direct to R2 |

## A/B results (2026-08-22, 3 symbols × 3 hours, mark_price)

| Metric | no-key API | API-key/S3 |
|---|---|---|
| Authentication | n/a (no auth headers observed) | `X-API-Key` header observed on all keyed calls; `POST /s3-credentials` HTTP 200 |
| Listing capability | metadata `list_symbols` only (927 symbols, 2.4 s); no bucket listing | `ListObjectsV2` exact-prefix: 9/9 objects found (16 pages, ~16 k keys, ~30 s) |
| Single object read | 5.77 s (incl. 1 s keyless pacing) | 1.25 s |
| Batch 9 objects | 14.89 s serial, 0.057 MiB/s | 5.55 s parallel (max_workers=8), 0.153 MiB/s (download-only) |
| Batch incl. listing (adapter `prove_funding_objects_s3`) | n/a | 32.77 s (listing dominates; 0.026 MiB/s) |
| Errors / 429 | 0 / 0 | 0 / 0 |
| Request limits | SDK free-tier pacing enforced | no 429 observed; credentials TTL ~14 398 s |

## Capability limitations found (must be recorded)

1. **Stored object spelling vs exact-key matching**: objects before the native-ZSTD cutover (2026-08-19) are stored as `.parquet.zst`; after it, `.parquet`. The no-key Worker endpoint aliases either spelling. The repo adapter's `prove_funding_objects_s3` matches the exact `.parquet` boundary key during listing, so it **fails closed for pre-2026-08-19 dates** (verified: 2026-08-18 listing found `BTCUSDT_mark_price.parquet.zst`, not `.parquet`). The SDK's `download_bulk`/`download_object` handles both spellings via `probe_alternate`, so a long-window S3 pull should use that path (or the adapter needs spelling-aware key resolution).
2. **S3 full-prefix listing is expensive**: one hour prefix is ~5 k keys / ~5 pages; 3 prefixes took ~30 s in this environment. With explicit symbol lists, `download_bulk` skips listing entirely (generated keys), which is the recommended path for a 124-day rebuild.
3. no-key API cannot list the bucket; its only listing is the metadata `symbols` endpoint.

## Scope guard

No changes to `data/cryptohftdata_long_window/`, `data/r3_window/`, H-XSEC R1 preregistration, evaluator, cost, Gate, evidence semantics, production, or Frozen Zone. No OOS/Discovery/Alpha/parameter research, no real trading, no push, no PR, no commit. No long-window download was started.
