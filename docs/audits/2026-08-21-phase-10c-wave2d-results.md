# PHASE 10C — Wave 2D: IS-Only Regime Calibration — Results & Adversarial Review

Date: 2026-08-21
Baseline HEAD: 9397cea
This phase commits: e28d836 (audit+design), 4762b56 (harness + 20-bar regime fix)

## WAVE 2D VERDICT

```
models compared     : BASELINE (vol 0.035, trend 0.02) vs CALIBRATED (IS-only)
calibration         : vol = IS 75th pct; trend = IS 80th pct of |momentum_20|
cells               : 27 W2A regime-MR cells x 2 models on SOL 1h + 19-symbol 4h panel
certified           : 0 (baseline and calibrated)
verdict             : NO_PROFITABLE_STRATEGY_FOUND; calibration is NOT a reliable improvement
```

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
```

## 1. Correctness fix applied (adversarial finding)

The research evaluator had a latent inconsistency: `causal_regime` (slow path)
classifies `trending` with 20-bar momentum, while `build_causal_frame` (fast
path) used 24-bar momentum. Wave 2D fixes this to the canonical 20-bar
definition, adds a regression test that forces the divergence, and keeps
`momentum_24` for the pre-registered MOM signal. This changes regime-conditioned
cell compositions relative to the Wave 2A/2B snapshots; verdicts are unchanged
(nothing was near certification).

## 2. Calibration results (OOS, baseline B vs calibrated C)

### SOL/USDT 1h (calibrated vol 0.0148, trend 0.0666)

| cell | B n | B net | B CI low | C n | C net | C CI low |
|---|---:|---:|---:|---:|---:|---:|
| TREND both h6 | 693 | -15.5 | -27.8 | 131 | -9.2 | -33.7 |
| TREND long h6 | 343 | -20.2 | -40.4 | 53 | +4.5 | -47.2 |
| RANG both h6 | 152 | -18.9 | -40.0 | 671 | -20.6 | -34.0 |
| HVOL both h12 | 0 | n/a | n/a | 20 | +151.9 | -1.5 |
| HVOL both h24 | 0 | n/a | n/a | 11 | +459.8 | +56.0 |

The calibrated HVOL cells become tradeable and show positive point estimates,
but the only cell with CI low > 22 (HVOL h24, +56.0) has n=11 < 50 -> rejected.

### 19-symbol 4h panel (calibrated vol 0.0175, trend 0.0829)

| cell | B n | B net | B CI low | C n | C net | C CI low |
|---|---:|---:|---:|---:|---:|---:|
| RANG both h6 | 30 | +35.0 | -105.6 | 171 | +67.8 | +6.8 |
| RANG short h6 | 18 | +81.5 | -167.3 | 70 | +88.6 | +40.3 |
| RANG long h6 | 12 | -34.7 | -114.1 | 101 | +53.3 | -64.8 |
| TREND both h6 | 185 | +53.3 | +13.4 | 27 | +38.7 | -1.7 |

`RANG short h6` calibrated reaches CI low +40.3 with n=70, which numerically
passes the CI and sample gates - but it is rejected because (a) venue cost is
unverified (`SPREAD_UNKNOWN_FAIL_CLOSED`), (b) the thresholds were fit on a
79-day IS for a 130-day OOS (overfit risk), (c) no multiplicity correction was
applied across 54 model-cell comparisons, and (d) the improvement comes mostly
from sample composition, not per-trade edge (B +81.5 vs C +88.6 per trade).

## 3. Anti-overfitting review

| Attack | Finding |
|---|---|
| calibration leakage | none - thresholds computed from IS window only; OOS untouched |
| threshold overfitting | 2 free parameters (pre-registered quantiles); risk present, bounded |
| regime selection bias | all 9 regime cells reported for both models |
| multiple testing | 27 cells x 2 models = 54 comparisons, 0 certified; verdict robust |
| model complexity | minimal (2 scalars); no additional complexity needed because no certified edge |
| regime instability | confirmed: calibration improves some cells and worsens others (SOL RANG worse, panel TREND worse) |
| symbol instability | per-symbol signs remain mixed in improved cells |
| venue cost | HYPOTHETICAL spread/slippage -> certification blocked by construction |

## 4. Interpretation

Calibration reshuffles regime composition and can raise CI via sample count, but
it does not create a stable, certified edge. Per the pre-registration, these are
research-improvement observations, not certification. The fixed 0.035/0.02
thresholds are not proven to be a binding alpha constraint.

## 5. Governance / Frozen Zone

Frozen Zone diff = ZERO (`layer5_execution/**`, `application/hitl_gate.py`
untouched). No Mainnet, no Paper/Shadow, no force_open / first-live-probe, no
22 bps / Certification / StrategyEngine / Risk / Safety / HITL changes.

## 6. Reproduction

`python -m sigforge.layer7_evolution.research --wave2d` ->
`data/phase10c/wave2d_results.json`. Targeted tests: 3 wave2d tests + 20-bar
regime regression + full research suite (80 passed).

