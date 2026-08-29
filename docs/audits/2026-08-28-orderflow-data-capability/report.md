# Order-Flow / Microstructure Data Capability — Pipeline Proven (validation window)

* Module: deterministic Binance futures aggTrades acquisition + validation +
  normalization + manifest/fingerprint + causal order-flow features.
* PHASE 1 audit: R2 bookTicker archive path REUSABLE (download/sha256/manifest/
  coverage); aggTrades provider/normalizer/features were MISSING -> implemented.
* PHASE 2 (real data): window 2023-06-01..03 x 19 symbols = 57/57 archives,
  sha256 verified, schema/monotonic/duplicate checks pass, 8,982,604 rows,
  coverage missing=[] corrupt=[]; manifest fingerprint
  `2dfc87926255dbca10697993c263d6234c7af8d54116e341c599f06ba80af273`,
  rebuild deterministic (fingerprint identical). `verdict=PASS` (validation window).
* PHASE 3: causal order-flow features computed on real data per 4h bar
  (signed volume / buy-sell imbalance / CVD / trade-count imbalance);
  offline unit tests 6/6 (schema, duplicates, monotonicity, causality,
  sign, missing-data fail-closed, fingerprint determinism).
* PHASE 4 (restricted opportunity audit): selected family design =
  **H-OFLOW-CHD-2026-08-R1** (cross-sectional short-horizon order-flow
  imbalance reversal: long lowest net-buy-pressure / short highest, trailing
  k=12 4h bars, primary h12). Economic mechanism (aggressor flow pressure /
  positioning reversal) is independent of H-XSEC/FUNDREV/VOLX/LIQX.
* PHASE 5 (prereg): **NOT performed** — research-window expansion is in
  progress (2023-06-01..07-31 x 19): 483/1159 files, 7/19 symbols complete,
  1.66 GB; `DATA_INSUFFICIENT_FOR_OOS` until full 19x61 coverage exists
  (resumable; APTUSDT-2023-06-27 transient gap resumed OK). The prereg must
  freeze a real dataset fingerprint, which does not exist until the full
  window is acquired. No prereg fabricated.
* Next: resume expansion (deterministic, skips existing) -> full coverage ->
  prereg -> READY_FOR_DISCOVERY_APPROVAL.
