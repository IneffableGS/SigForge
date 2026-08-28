# H-XSEC-4H-CHD-2026-08-R1 — Frozen OOS Execution Report

* Date: 2026-08-28 · Mode: pre-registered OOS execution only. No Discovery,
  parameter search/adjustment, alpha scan, or result-driven cell selection.
  No returns were used to modify anything; the 9-cell grid ran once, in the
  frozen order, and all cells are reported (no partial publication).
* Dataset: `data/cryptohftdata_long_window_s3`
* Dataset fingerprint: `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
* Spec SHA-256: `1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648`
* Git HEAD (runner provenance): `eba791e8080e55bb30aa8d4c08c25f6626979821`
* Verdict: **OOS completed; 0/9 cells certification-eligible (all FAIL)**
* Independent OOS verifier: **PASS** (deterministic reproducibility, 9/9 cells)

## Protocol (frozen, unchanged)
* Split: `wave2a._window_bounds(n=746, horizon, oos_frac=0.6)`; IS `[40, 446]`;
  OOS starts 460/471/495 for h=6/12/24; purge=h; embargo=max(h, 7).
* Signal: causal cross-sectional trailing k-bar return ranks, top-3 long /
  bottom-3 short, symbol-lex tie-break; entry t+1 open, exit t+1+h close,
  non-overlapping (sampling_interval=horizon).
* Cost: `base_round_trip_cost_bps()` = 18.1 bps + real per-bar funding
  (long-pay / short-receive). `venue_cost_verified=false`; measured spread NOT
  added (CHD prereg section 6).
* CI: `time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)`.
* Gate: pooled OOS samples >= 50, pooled OOS net edge > 0, CI lower >= 22 bps;
  all cells carry `MULTIPLICITY_CORRECTION_REQUIRED`; nothing auto-certified.

## 9-cell OOS results (pooled across 19 symbols)

| cell | ISn | OOSn | gross bps | total cost bps | net bps | CI low bps | status |
|---|---:|---:|---:|---:|---:|---:|---|
| k6-h6 | 408 | 282 | 17.3 | 19.2 | -1.9 | -19.4 | FAIL |
| k6-h12 | 204 | 132 | 24.4 | 20.0 | +4.5 | -73.1 | FAIL |
| k6-h24 | 102 | 60 | 0.8 | 22.3 | -21.5 | -150.3 | FAIL |
| k12-h6 | 408 | 282 | 34.0 | 19.4 | +14.6 | -11.9 | FAIL |
| k12-h12 | 204 | 132 | 6.8 | 19.8 | -13.0 | -100.0 | FAIL |
| k12-h24 | 102 | 60 | 37.9 | 20.6 | +17.3 | -54.5 | FAIL |
| k24-h6 | 408 | 282 | 23.7 | 19.3 | +4.5 | -13.6 | FAIL |
| k24-h12 | 204 | 132 | 12.6 | 20.3 | -7.7 | -62.2 | FAIL |
| k24-h24 | 102 | 60 | 90.8 | 21.8 | +69.0 | +0.6 | FAIL |

* `certification_eligible_cells`: **NONE**.
* Dominant failure reasons: `CI_BELOW_THRESHOLD` (all cells), plus
  `NEGATIVE_NET_EDGE` where net <= 0; `SPREAD_UNKNOWN_FAIL_CLOSED` and
  `MULTIPLICITY_CORRECTION_REQUIRED` recorded on every cell per frozen
  semantics. Sample gate (>=50) is satisfied by all cells (60..282 legs).

## Independent verification
`oos_verifier.py` re-read the dataset and published `oos_results.json` without
reusing runner state, then independently re-executed the frozen protocol:
* dataset fingerprint stored=rebuilt=expected; 19 symbols; 746 common bars;
  funding coverage 746/746 per symbol; 373 funding rows per symbol;
* per-cell window splits recomputed and matched;
* IS/OOS/degraded/stressed metrics, pooled sample counts, CI, per-symbol
  counts, and gate verdicts matched the runner output exactly
  (deterministic reproducibility PASS); 9/9 cells present (no partial
  publication).

## Frozen Zone / git
* No modification to preregistration, prereg lock, evaluator, validation, Gate,
  governance, production, `data/r3_window`, or Frozen Zone.
* USER WIP untouched and not staged. No push, no PR, no trading; no rerun of
  unregistered experiments; nothing selected/adjusted from results.

Artifacts in this dir: `oos_runner.py`, `oos_verifier.py`, `oos_results.json`,
`oos_verify_report.json`. Runner also wrote
`data/cryptohftdata_long_window_s3/research/h_xsec_chd_2026_08_r1_results.json`.
