# PHASE 10C — Wave 2A: Regime-Conditioned Mean Reversion — Results & Adversarial Review

Date: 2026-08-21
Baseline HEAD: efc55c6 (PHASE 10B closed NO_PROFITABLE_STRATEGY_FOUND)
This phase commits: 8b4d6aa (audit+design), bccf38f (harness)

## PHASE 10C VERDICT

```
hypothesis tested : W2A-MR-{RANG,TREND,HVOL} x {both,long,short} (9 cells)
symbols           : SOL/USDT (1h) + 19 symbols 4h panel
horizons          : h6 / h12 / h24 (bars of the timeframe)
regimes           : ranging / trending / high_volatility
long/short        : both legs, separately and combined
total tests       : 54 (2 datasets x 9 cells x 3 horizons)
best net alpha    : +204.1 bps (panel 4h, h12, ranging, long, n=7) — sample-insufficient
best CI lower     : -17.54 bps (panel 4h, h6, trending, long, n=110)
certified candidate : NONE
```

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
```

No cell satisfies `net CI lower >= 22 bps` with `>= 50` samples. The gate was
not relaxed; no sample/evidence was manufactured.

## 1. Protocol

- Signal: RSI(14) < 30 long / > 70 short, restricted to a pre-registered causal
  regime (ranging / trending / high_volatility) and direction scope.
- Entry: next-bar open after the decision bar (no same-bar execution).
- Exit: fixed-horizon close (`horizon` bars after entry).
- Sampling: non-overlapping, one decision every `horizon` bars.
- Split: first 60% calibration/IS, last 40% OOS, purge = horizon, embargo =
  max(horizon, 1% of bars).
- Cost: canonical round trip = 10 bps fee + 4 bps spread + 4 bps slippage +
  0.1 bps precision = 18.1 bps base, plus **actual per-symbol funding** at entry
  (charged to longs, credited to shorts). UNKNOWN funding fails closed.
- CI: percentile bootstrap; **time-clustered** bootstrap for the pooled
  19-symbol panel (contemporaneous symbols resampled together).
- Reproduce: `python -m sigforge.layer7_evolution.research --wave2a`
  (writes `data/phase10c/results.json`; funding cache in
  `data/phase10c/funding/` with provenance manifest).

## 2. OOS summary (54 cells, none certified)

### 19-symbol 4h panel (multi-symbol)

| cell | h | n | net | CI low | CI high |
|---|---|---:|---:|---:|---:|
| RANG both | 6 | 57 | +19.4 | -95.4 | +141.3 |
| RANG long | 6 | 29 | -42.0 | -125.3 | +42.8 |
| RANG short | 6 | 28 | +83.1 | -132.8 | +313.4 |
| TREND both | 6 | 186 | +21.4 | -46.7 | +77.4 |
| TREND long | 6 | 110 | +61.0 | **-17.5** | +128.3 |
| TREND short | 6 | 76 | -35.9 | -142.8 | +53.3 |
| HVOL (all) | 6 | 0 | n/a | n/a | n/a |
| RANG both | 12 | 18 | -46.7 | -300.9 | +172.0 |
| RANG long | 12 | 7 | +204.1 | -5.6 | +469.3 |
| RANG short | 12 | 11 | -206.4 | -817.5 | +177.1 |
| TREND both | 12 | 91 | +44.7 | -113.3 | +165.8 |
| TREND long | 12 | 40 | +104.9 | -145.0 | +254.8 |
| TREND short | 12 | 51 | -2.6 | -218.5 | +135.1 |
| RANG both | 24 | 7 | +98.8 | -253.4 | +269.0 |
| RANG long | 24 | 2 | -253.4 | n/a | n/a |
| RANG short | 24 | 5 | +239.7 | +122.4 | +269.0 |
| TREND both | 24 | 27 | +6.1 | -207.8 | +165.6 |
| TREND long | 24 | 9 | +127.3 | -613.5 | +549.7 |
| TREND short | 24 | 18 | -54.4 | -293.6 | +99.6 |
| HVOL (all) | 12/24 | 0 | n/a | n/a | n/a |

### SOL/USDT 1h (single symbol, long history)

| cell | h | n | net | CI low | CI high |
|---|---|---:|---:|---:|---:|
| RANG both | 6 | 193 | -6.0 | -32.2 | +20.2 |
| RANG long | 6 | 96 | +1.4 | -30.2 | +30.4 |
| RANG short | 6 | 97 | -13.3 | -58.3 | +29.6 |
| TREND both | 6 | 652 | -19.2 | -34.6 | -3.3 |
| TREND long | 6 | 321 | -19.1 | -44.2 | +5.4 |
| TREND short | 6 | 331 | -19.2 | -39.2 | +1.8 |
| RANG both | 12 | 99 | +29.5 | -19.5 | +78.9 |
| RANG long | 12 | 55 | +45.1 | -18.4 | +109.5 |
| RANG short | 12 | 44 | +10.0 | -62.9 | +89.9 |
| TREND both | 12 | 332 | -27.0 | -63.6 | +7.9 |
| TREND long | 12 | 164 | -29.3 | -82.1 | +22.6 |
| TREND short | 12 | 168 | -24.7 | -73.1 | +22.7 |
| RANG both | 24 | 47 | +42.7 | -56.3 | +142.6 |
| RANG long | 24 | 24 | +26.4 | -105.4 | +168.5 |
| RANG short | 24 | 23 | +59.7 | -99.8 | +211.6 |
| TREND both | 24 | 160 | +4.2 | -70.7 | +74.9 |
| TREND long | 24 | 71 | +19.5 | -101.7 | +138.4 |
| TREND short | 24 | 89 | -8.0 | -91.8 | +77.2 |
| HVOL (all) | 6/12/24 | 0-1 | n/a | n/a | n/a |

## 3. Key findings

1. **Regime conditioning directionally helps mean reversion on SOL 1h**: the
   unfiltered MR-1 at h12 was net -15.9 bps (PHASE 10B); restricting to
   `ranging` gives +29.5 bps (h12) with n=99. This is a real regime-conditional
   signal, but CI lower = -19.5 bps -> not statistically certified.
2. **Best multi-symbol cell**: panel h6 `TREND long` net +61.0 bps (n=110,
   CI lower -17.5). Per-symbol signs are mixed (AVAX +233, SUI +228, OP +200,
   DOT +146, SOL +155 vs ADA -25, APT -42, ARB -104, BTC -13, UNI -75) -> not
   symbol-stable.
3. **High-volatility cells are not evaluable in OOS** on either dataset at the
   pre-registered 3.5% hourly/4h-vol threshold (0 trades). This regime
   conditioning is not actionable on the available windows.
4. **panel h24 RANG short** shows a positive CI (n=5, CI [+122, +269]) but fails
   the >= 50 independent-sample gate and is a cherry-pick trap; it is reported
   and rejected.

## 4. Adversarial review

| Attack | Finding |
|---|---|
| lookahead | none - all features/regime/funding backward-only at decision bar |
| label leakage | none - no labels used in the signal |
| regime leakage | none - regime label is causal (bars[0..t]) |
| same-bar execution | none - entry at open[t+1] |
| survivorship bias | P1 - 4h panel is a currently-listed large-cap universe; delisted symbols absent. Single-symbol SOL is a survivor. |
| symbol selection bias | none in reporting - all 19 symbols in every cell; per-symbol signs mixed |
| long/short cherry-picking | none - both/long/short reported for every cell |
| regime cherry-picking | none - all 3 regimes reported; HVOL not evaluable, disclosed |
| parameter tuning | none - RSI 14/30/70 and regime thresholds pre-registered from prior waves |
| multiple testing | 54 tests; none passed, so the verdict is robust; if any cell passes later, Bonferroni (0.05/54) applies |
| cost understatement | P2 - spread/slippage are 2 bps/leg estimates (not per-symbol venue data); impact=0 valid only for small notional |
| funding sign | handled - longs pay, shorts receive actual funding |
| turnover omission | reported per cell (0.002-0.032 trades/bar) |
| autocorrelation / CI | P2 - non-overlapping samples; pooled panel uses time-clustered bootstrap; within-symbol regime-spell autocorrelation not block-bootstrapped |
| candidate bypass certification | none - 22 bps value sourced from `production_contract`; verdict enforced inline |
| StrategyEngine bypass | none - no changes to StrategyEngine; no candidate produced |
| MAE ex-post | MAE is post-hoc diagnostic only, never used in decisions |

No P0 introduced.

## 5. Governance / scope

- Frozen Zone diff = ZERO (`layer5_execution/**`, `application/hitl_gate.py`
  untouched).
- No Mainnet orders, no force_open / first-live-probe involvement, no 22 bps /
  Certification / Risk / Safety / HITL changes.
- Funding for the 4h panel was acquired from the Binance FAPI public fundingRate
  endpoint (read-only, same mechanism as the repo's existing acquisition
  module) and cached with provenance; no fabricated data.

## 6. Next steps (research only)

- Wave 2B: re-test `ranging`-conditioned MR with per-symbol venue spread data
  and a time-block bootstrap.
- Wave 2C: cross-sectional funding-rank carry across the 19-symbol panel
  (improves sample counts for the funding hypothesis).
- Wave 2D: replace the fixed regime thresholds with a calibrated regime model
  (fit on IS only), then re-test on OOS.

Until a cell satisfies `net CI lower >= 22 bps + >= 50 samples + multi-symbol
stability + complete cost + no leakage`, the verdict remains
NO_PROFITABLE_STRATEGY_FOUND and PHASE 11 stays blocked.
