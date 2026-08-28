# CryptoHFTData Modern Long-Window — Authenticated Hybrid Transport Reality Audit

- Date: 2026-08-28
- Scope: data engineering / source reality / independent verification / H-XSEC loader mechanics only.
  No OOS, Discovery, Alpha, parameter research, SNR, win-rate, or certification.
- Verdict: **PASS**
- Dataset root: `data/cryptohftdata_long_window_s3` (new, independent; no-key dataset at
  `data/cryptohftdata_long_window/` untouched)
- Dataset name: `panel-19x4h-cryptohftdata-modern-long-window`
- Deterministic fingerprint: `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`

## Transport matrix (recorded per data type, no "fully S3" claim)

| Layer | Transport | Authentication | no-key fallback |
|---|---|---|---|
| Candles | `keyed_worker` (SDK `get_candles`, `api_key` query param) | authenticated | false |
| Funding | `keyed_s3` (SDK `download_object` + `probe_alternate`) | authenticated | false |
| Overall | authenticated hybrid | authenticated | false |

- `/s3-credentials` HTTP 200, bucket `cryptohftdata-processed`, `X-API-Key` header observed.
- Worker download endpoint was instrumented: `_download_object_via_api` / `_download_single_file`
  (funding phase) and free-tier pacing raise if called; none were observed.
- Candles used the API-key authenticated Worker because the S3 credential scope denies
  `candles/v1/*` (see `transport_blocker_evidence.json`); this was the explicitly approved
  hybrid plan, not a no-key fallback.

## Dataset

| Item | Result |
|---|---|
| Window | `2026-04-25T00:00:00Z` .. `2026-08-27T04:00:00Z` (closed bar end; 746 bars) |
| Span | ~124.17 days |
| Symbols | 19 / 19 |
| Candle rows per symbol | 746 (total 14,174) |
| Funding rows per symbol | 373 (total 7,087) |
| Required / validated funding objects | 7,087 / 7,087 |
| Funding object spelling | 437 `.parquet` + 6,650 `.parquet.zst` |
| Cutover-day detail | 2026-08-19 00:00/08:00 UTC objects resolve to `.parquet.zst`; 16:00 onward `.parquet` |
| Candle partitions | 5 per symbol (2026-04..2026-08), keyed Worker fetch, SDK schema/row validation |

## Integrity (builder + independent verifier)

| Check | Result |
|---|---|
| Candle duplicates / gaps / missing grid bars | 0 / 0 / 0 per symbol |
| Funding duplicates / missing boundaries / grid violations | 0 / 0 / 0 per symbol |
| OHLCV problems | 0 |
| Funding coverage (E2E loader) | 100% per symbol |
| Causal alignment checks | 14,174 |
| Source-object proof (funding) | 7,087 records: boundary match, resolved spelling, SHA-256, wire/parsed sizes, row counts, funding rate |
| Manifest SHA-256 per canonical CSV | present in `manifest.json` |
| Fingerprint rebuilt (verifier, stdlib-only) | matches |
| Independent verifier | **PASS** (problems: none) |
| H-XSEC loader mechanics E2E | **PASS** (19/19 symbols, 746 bars, 180 mechanics records, entry/exit bounds ok; no research stats) |

## Performance vs previous no-key build

| Metric | no-key build (2026-08-27) | hybrid build (this run) |
|---|---|---:|
| Funding download/validation | 7,843.4 s (0.902 objects/s) | 5,054.7 s (1.402 objects/s, 0.1034 MiB/s) |
| Funding wall-clock speedup | — | ~1.55× |
| Candles | cache-assisted 15.9 s | cache-validated 30.7 s; full keyed-Worker fetch ~44 min (5 partitions/symbol) |
| Total (this published run, candle cache hits) | — | 5,088.9 s |

Note: the hybrid funding phase ran at 4 workers with transient mid-stream retries (fresh
S3 provider per retry); R2 dropped some connections under sustained load. Funding is faster
than the no-key baseline but not the 2.7× spike figure, which was measured on 9 objects
without drops. Candles via the keyed Worker are the bottleneck (~2.3 min/symbol).

## Commit chain (milestone commits)

1. `27addff` audit(research): cryptohftdata S3 transport blocker fail-closed
2. `6cbdfe6` feat(research): hybrid transport long-window build verify e2e
3. `52b985e` fix(research): resilient cryptohftdata funding S3 retries with fresh credentials
4. (verifier spelling/fix commit)
5. (build artifacts commit)
6. (independent verification commit)
7. (H-XSEC mechanics E2E + this audit commit)

The dataset manifest does not embed a git HEAD (builder provenance = the committed script
hashes above; `git_head` was intentionally not required by the verifier).

## Scope guard / Frozen Zone

- `data/r3_window`, H-XSEC R1 preregistration, evaluator, cost, Gate, evidence semantics,
  production, and Frozen Zone: **unchanged**.
- Existing USER WIP: untouched and not staged. No push, no PR, no real trading, no new
  preregistration, no Wave/Sprint/backlog created.
- API key: in-memory only, redacted from logs, never written to evidence, manifest, code, or Git.
