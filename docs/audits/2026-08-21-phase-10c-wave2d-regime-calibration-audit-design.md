# PHASE 10C — Wave 2D: IS-Only Regime Model Calibration (audit + pre-registration)

Date: 2026-08-21
Baseline HEAD: 9397cea (Wave 2C closed; funding carry direction CLOSED)

## 1. Read-only audit

### 1.1 Fixed regime thresholds used so far

- `causal_regime(bars, index)` (evaluator.py): 20-bar vol > 0.035 ->
  `high_volatility`; else |20-bar return| > 0.02 -> `trending`; else `ranging`.
- `build_causal_frame` (features.py) reproduces the same thresholds in vectorized
  form for the fast path.
- These are the only thresholds that condition Wave 2A/2B cells; Wave 2C funding
  carry is regime-independent.

### 1.2 Other regime engines

`RegimeEngineV2/V3` exist but are snapshot-based (news/FGI-capable) and are not
used by the research evaluator; they are out of scope for this wave.

### 1.3 Which parameters are allowed to be IS-calibrated

Exactly two scalar thresholds, selected by a pre-registered rule:

- vol threshold: 75th percentile of IS rolling-20 volatility.
- trend threshold: 80th percentile of IS |20-bar return|.

Only the IS window (first 60% before purge) may be used to compute these values;
the OOS window is untouched during calibration. The selection rule (percentiles)
is fixed before OOS; the values are data-derived from IS only.

## 2. Pre-registered design

### 2.1 Comparison

Same OOS data, same cells, two regime models:

| model | vol threshold | trend threshold |
|---|---|---|
| BASELINE (fixed) | 0.035 | 0.02 |
| CALIBRATED (IS-only) | IS 75th pct of vol | IS 80th pct of |mom20| |

Cells: W2A regime-MR (ranging/trending/high_volatility x both/long/short) x
h6/h12/h24, on SOL 1h and the 19-symbol 4h panel.

### 2.2 Protocol (identical to Wave 2A/2B)

RSI(14) extremes, causal regime at decision bar, entry `open[t+1]`, exit
`close[t+1+horizon]`, non-overlapping sampling, purge = horizon, embargo = 1%,
canonical base cost 18.1 bps (HYPOTHETICAL spread/slippage) + real funding,
time-block bootstrap CI, plus cost-stressed (x1.5) and degraded-OOS (second
half) diagnostics.

### 2.3 Certification gate (unchanged)

net CI lower >= 22 bps + >= 50 samples + positive net + venue-verified complete
cost + stability + no leakage. Spread remains HYPOTHETICAL -> no cell can
certify this wave by construction (same as 2B/2C).

### 2.4 Anti-overfitting rules

- Calibration uses IS only; OOS never touches the thresholds.
- 2 free parameters maximum; if the calibrated model needs more to show an
  effect, the added complexity is rejected.
- Regime distribution, symbol stability, and cost-stressed OOS are reported so a
  "calibration improvement" is distinguished from certification.
- A calibrated model that only raises the OOS point estimate while CI stays far
  below 22 bps is classified as a research improvement, not certification.

### 2.5 Code (research layer only)

- `features.build_causal_frame`: add optional `vol_threshold` / `trend_threshold`
  params (backward compatible).
- New `wave2d.py`: IS calibration, parametrized cell runner, comparison report
  -> `data/phase10c/wave2d_results.json`.
- `__main__.py`: `--wave2d` entrypoint.

Frozen Zone untouched.

