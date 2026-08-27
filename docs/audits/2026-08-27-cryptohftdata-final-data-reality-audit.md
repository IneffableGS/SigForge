# CryptoHFTData Final Data Reality Audit — Checkpoint 5

- Date: 2026-08-27
- Verdict: **PASS**
- Reality classification: **REAL LIVE SOURCE / REAL CANONICAL DATA**

## Source reality

| Property | Observed reality |
|---|---|
| Provider API | CryptoHFTData LIVE API |
| Dataset build mode | no-key free-tier API, real network download |
| SDK | `cryptohftdata` 0.7.0 |
| Required workaround | base URL `https://api.cryptohftdata.com`; JWT disabled |
| Venue | `binance_futures` |
| Candles | vendor monthly/manifest-backed 4h candle path, `allow_partial=False` |
| Funding | extracted from exact mark_price hourly objects |
| Mock/synthetic/fabricated data | none |

## Canonical data reality

| Property | Observed reality |
|---|---|
| Canonical root | `data/cryptohftdata_window/` |
| Window | `2026-08-18T00:00:00Z..2026-08-26T20:00:00Z` |
| Symbol universe | all 19 symbols |
| Common bars per symbol | 54 |
| Funding rows per symbol | 27 |
| Candle gaps/duplicates | 0 / 0 |
| Missing funding boundaries | 0 |
| Funding duplicate/boundary violations | 0 |
| Funding missing source objects | 0 |
| Exact funding object keys retained | 513 |
| Causal funding checks | 1,026 PASS |
| Dataset fingerprint | `a43f1ad40e46596b2f716847fd371bc8e99eb687aa6a77490dd3204cca837f0d` |

The 19 symbols are ADA, APT, ARB, ATOM, AVAX, BCH, BNB, BTC, DOGE, DOT,
ETH, LINK, LTC, NEAR, OP, SOL, SUI, UNI, and XRP. Every symbol has the same
above counts and zero quality findings.

## Reality checks performed

- Re-read all canonical CSVs independently of the builder.
- Verified all 4h timestamps from exact requested start through exact end.
- Verified all 27 settlements per symbol are exactly on the UTC 00/08/16 grid.
- Verified latest-funding causal alignment for every bar.
- Recomputed every canonical SHA-256, manifest consistency, and fingerprint.
- Re-downloaded fixed BTC/SOL/XRP samples from LIVE API after publication;
  all 9 candle samples and 9 funding samples matched exactly.
- Loaded the dataset through the H-XSEC-compatible file/evaluator mechanics
  path; 19/19 symbols loaded with 100% funding coverage.

This is a data-reality audit only. It does not assert Alpha, certify a
candidate, or authorize live trading.
